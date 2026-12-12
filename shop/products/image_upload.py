"""Superuser-only image attachment to existing products by SKU."""
import re
import uuid
import zipfile
from pathlib import PurePosixPath

from django import forms
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.files.base import ContentFile
from django.db import transaction
from django.shortcuts import render
from .bulk_import import read_images, MAX_ZIP, MAX_ROWS
from .models import Product


class ImageUploadForm(forms.Form):
    images = forms.FileField(label="Product images ZIP")


def prepare_images(upload):
    if upload.size > MAX_ZIP:
        raise ValueError("ZIP exceeds 40 MB.")
    with zipfile.ZipFile(upload) as archive:
        entries = archive.infolist()
        if not entries or len(entries) > MAX_ROWS:
            raise ValueError("ZIP must contain 1–200 root-level product images.")
        names = [entry.filename for entry in entries]
    seen, rows = set(), []
    for name in names:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}\.(?:jpg|jpeg|png|webp)", name, re.I):
            raise ValueError(f"Invalid filename: {name}. Use SKU.webp or another supported image extension, with no folders.")
        sku = PurePosixPath(name).stem
        if sku.casefold() in seen:
            raise ValueError(f"Duplicate SKU in ZIP: {sku}")
        seen.add(sku.casefold())
        matches = list(Product.objects.filter(sku__iexact=sku)[:2])
        if len(matches) != 1 or matches[0].sku != sku:
            raise ValueError(f"SKU must match exactly one existing product: {sku}")
        product = matches[0]
        rows.append({"id": product.pk, "sku": sku, "name": product.name,
                     "filename": name, "skip": bool(product.image)})
    upload.seek(0)
    images = read_images(upload, set(names))
    return rows, images


def attach_images(rows, images):
    written = []
    count = 0
    try:
        with transaction.atomic():
            for row in rows:
                product = Product.objects.select_for_update().get(pk=row["id"])
                if product.sku != row["sku"] or Product.objects.filter(sku__iexact=row["sku"]).count() != 1:
                    raise ValueError(f"SKU changed or is no longer unique: {row['sku']}")
                if product.image:
                    continue
                storage = product.image.storage
                filename = storage.save("products/imported/" + uuid.uuid4().hex + ".webp",
                                        ContentFile(images[row["filename"]]))
                written.append((storage, filename))
                # Update only the image field, never the name, price, stock or any other field.
                updated = Product.objects.filter(pk=product.pk, image__in=[""]).update(image=filename)
                if not updated:
                    updated = Product.objects.filter(pk=product.pk, image__isnull=True).update(image=filename)
                if updated != 1:
                    raise ValueError(f"Image changed during upload: {row['sku']}. Please preview again.")
                count += 1
    except Exception:
        for storage, filename in written:
            try:
                storage.delete(filename)
            except OSError:
                pass
        raise
    return count


def upload_product_images(model_admin, request):
    if not request.user.is_superuser:
        raise PermissionDenied
    form = ImageUploadForm(request.POST or None, request.FILES or None)
    rows, errors, imported = [], [], False
    if request.method == "POST" and form.is_valid():
        try:
            rows, images = prepare_images(form.cleaned_data["images"])
            if request.POST.get("action") == "attach":
                count = attach_images(rows, images)
                imported = True
                messages.success(request, f"Attached {count} images; {len(rows) - count} existing images preserved.")
        except (ValueError, OSError, zipfile.BadZipFile, Product.DoesNotExist, RuntimeError) as exc:
            errors = [str(exc)]
            rows = []
    context = {**model_admin.admin_site.each_context(request),
               "title": "Upload images to existing products", "opts": model_admin.model._meta,
               "form": form, "rows": rows, "errors": errors, "imported": imported}
    return render(request, "admin/products/product/image_upload.html", context)
