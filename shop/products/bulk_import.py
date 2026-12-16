"""Staff-only, create-only CSV catalogue importer. No remote image fetching."""
import csv
import io
import re
import uuid
import warnings
import zipfile
from decimal import Decimal, InvalidOperation
from pathlib import PurePosixPath

from PIL import Image, ImageOps, UnidentifiedImageError
from django import forms
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.shortcuts import render
from .models import Category, Product

HEADERS = ('sku', 'name', 'category', 'category_label', 'description', 'price', 'inventory', 'image', 'alt_tag')
MAX_CSV = 1024 * 1024
MAX_ZIP = 40 * 1024 * 1024
MAX_IMAGE = 8 * 1024 * 1024
MAX_ROWS = 200
MAX_PIXELS = 16_000_000

class BulkImportForm(forms.Form):
    catalogue = forms.FileField(label='Products CSV')
    images = forms.FileField(label='Images ZIP (optional)', required=False)


def clean_image(raw):
    with warnings.catch_warnings():
        warnings.simplefilter('error', Image.DecompressionBombWarning)
        with Image.open(io.BytesIO(raw)) as im:
            if im.format not in {'JPEG', 'PNG', 'WEBP'} or im.width * im.height > MAX_PIXELS or getattr(im, 'is_animated', False):
                raise ValueError('Only single-frame JPEG, PNG or WebP images up to 16 megapixels are allowed.')
            im.load()
            im = ImageOps.exif_transpose(im)
            im.thumbnail((1800, 1800))
            im = im.convert('RGBA' if 'A' in im.getbands() or 'transparency' in im.info else 'RGB')
            out = io.BytesIO()
            im.save(out, format='WEBP', quality=88)
            return out.getvalue()


def read_images(upload, requested):
    if not requested:
        return {}
    if not upload or upload.size > MAX_ZIP:
        raise ValueError('A ZIP of up to 40 MB is required for the referenced images.')
    result = {}
    with zipfile.ZipFile(upload) as archive:
        entries = archive.infolist()
        if len(entries) > 400 or sum(e.file_size for e in entries) > 100 * 1024 * 1024:
            raise ValueError('ZIP contains too many files or exceeds 100 MB unpacked.')
        index = {}
        for entry in entries:
            if entry.is_dir():
                continue
            name = entry.filename
            if '/' in name or '\\' in name or name in ('.', '..') or name in index:
                raise ValueError('ZIP must contain unique image filenames at its root, without folders.')
            index[name] = entry
        for name in requested:
            entry = index.get(name)
            if entry is None or entry.file_size > MAX_IMAGE or entry.flag_bits & 1:
                raise ValueError(f'Missing, encrypted or oversized image: {name}')
            if PurePosixPath(name).suffix.lower() not in {'.jpg', '.jpeg', '.png', '.webp'}:
                raise ValueError(f'Unsupported image extension: {name}')
            try:
                with archive.open(entry) as f:
                    raw = f.read(MAX_IMAGE + 1)
                if len(raw) > MAX_IMAGE:
                    raise ValueError('Image exceeds 8 MB.')
                result[name] = clean_image(raw)
            except (OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
                raise ValueError(f'Invalid image {name}: {exc}') from exc
            if sum(map(len, result.values())) > 64 * 1024 * 1024:
                raise ValueError('Processed images exceed 64 MB; split the batch.')
    return result


def prepare(catalogue, images):
    if catalogue.size > MAX_CSV:
        raise ValueError('CSV exceeds 1 MB.')
    raw = catalogue.read(MAX_CSV + 1).decode('utf-8-sig')
    reader = csv.DictReader(io.StringIO(raw, newline=''), strict=True)
    if not reader.fieldnames or len(reader.fieldnames) != len(HEADERS) or set(reader.fieldnames) != set(HEADERS):
        raise ValueError('CSV headers must be exactly: ' + ', '.join(HEADERS))
    rows, seen, labels, errors = [], set(), {}, []
    for number, row in enumerate(reader, 2):
        if number > MAX_ROWS + 1:
            raise ValueError('Maximum 200 products per batch.')
        try:
            if None in row or any(v is None for v in row.values()):
                raise ValueError('Wrong number of columns.')
            row = {k: v.strip() for k, v in row.items()}
            sku = row['sku']
            if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,99}', sku):
                raise ValueError('SKU must contain 1–100 letters, digits, dots, underscores or hyphens.')
            if sku.casefold() in seen:
                raise ValueError('Duplicate SKU in CSV.')
            seen.add(sku.casefold())
            if Product.objects.filter(sku__iexact=sku).exists():
                raise ValueError('SKU already exists; this importer never overwrites products.')
            category, label = row['category'], row['category_label']
            if not re.fullmatch(r'[a-z0-9_]{1,100}', category) or not label or len(label) > 254:
                raise ValueError('Category needs a lowercase identifier and a display label.')
            if category in labels and labels[category] != label:
                raise ValueError('Conflicting labels for category.')
            labels[category] = label
            if Category.objects.filter(name=category).count() > 1:
                raise ValueError('Duplicate category in database; resolve it first.')
            if not row['name'] or len(row['name']) > 254 or not row['description'] or len(row['description']) > 12000:
                raise ValueError('Name (1–254 characters) and description (1–12000) required.')
            if not row['alt_tag'] or len(row['alt_tag']) > 254:
                raise ValueError('Alt text is required, maximum 254 characters.')
            if not re.fullmatch(r'\d{1,4}(\.\d{1,2})?', row['price']):
                raise ValueError('Price must be 0–9999.99 SEK using a decimal point.')
            price = Decimal(row['price'])
            if not re.fullmatch(r'\d{1,5}', row['inventory']) or int(row['inventory']) > 32767:
                raise ValueError('Stock must be a whole number between 0 and 32767.')
            inventory = int(row['inventory'])
            if price <= 0 and inventory > 0:
                raise ValueError('Products with stock require a positive price.')
            if sku.upper().startswith('SSM-DEMO-') and inventory != 0:
                raise ValueError('Demo SKU must have zero stock.')
            image = row['image']
            if image and (not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,159}', image) or image in ('.', '..')):
                raise ValueError('Image must be a simple filename, not a path or URL.')
            row.update(price=price, inventory=inventory)
            rows.append(row)
        except (ValueError, InvalidOperation) as exc:
            errors.append(f'Row {number}: {exc}')
    if errors:
        raise ValueError('\n'.join(errors))
    if not rows:
        raise ValueError('No product rows found.')
    return rows, read_images(images, {r['image'] for r in rows if r['image']})


def apply_rows(rows, images):
    written = []
    try:
        with transaction.atomic():
            for row in rows:
                if Product.objects.filter(sku__iexact=row['sku']).exists():
                    raise ValueError('SKU already exists: ' + row['sku'])
                category, _ = Category.objects.get_or_create(name=row['category'], defaults={'friendly_name': row['category_label']})
                product = Product(category=category, sku=row['sku'], name=row['name'], description=row['description'], price=row['price'], inventory=row['inventory'], alt_tag=row['alt_tag'], clearance=False, deals=False)
                if row['image']:
                    storage = product.image.storage
                    name = storage.save('products/imported/' + uuid.uuid4().hex + '.webp', ContentFile(images[row['image']]))
                    written.append((storage, name))
                    product.image.name = name
                product.full_clean()
                product.save()
    except Exception:
        for storage, name in written:
            try:
                storage.delete(name)
            except OSError:
                pass
        raise


def import_products(model_admin, request):
    if not request.user.is_superuser:
        raise PermissionDenied
    form = BulkImportForm(request.POST or None, request.FILES or None)
    rows, errors, imported = [], [], False
    if request.method == 'POST' and form.is_valid():
        try:
            rows, images = prepare(form.cleaned_data['catalogue'], form.cleaned_data['images'])
            if request.POST.get('action') == 'import':
                apply_rows(rows, images)
                imported = True
                messages.success(request, f'Imported {len(rows)} products.')
        except (ValueError, UnicodeError, csv.Error, zipfile.BadZipFile, RuntimeError, ValidationError) as exc:
            errors = str(exc).splitlines()
            rows = []
    context = {**model_admin.admin_site.each_context(request), 'title': 'Import products and images', 'opts': model_admin.model._meta, 'form': form, 'rows': rows, 'errors': errors, 'imported': imported}
    return render(request, 'admin/products/product/bulk_import.html', context)
