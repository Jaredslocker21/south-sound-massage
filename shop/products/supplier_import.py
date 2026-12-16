"""Explicit staging import of a normalized SEK CSV, not a live DropXL connector."""
import csv
import io
import re
from decimal import Decimal
from django import forms
from django.db import transaction
from django.core.exceptions import PermissionDenied
from django.contrib import messages
from django.shortcuts import render
from django.utils import timezone
from .models import Supplier, SupplierListing

HEADERS = ('supplier_sku', 'title', 'supplier_stock', 'supplier_cost_sek', 'package_size')
MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 2000


class SupplierImportForm(forms.Form):
    supplier = forms.ModelChoiceField(queryset=Supplier.objects.all())
    catalogue = forms.FileField(label='Normalized supplier CSV')
    apply_changes = forms.BooleanField(required=False, label='Apply to supplier staging records (never store inventory)')


def parse_supplier_csv(upload):
    if upload.size > MAX_BYTES:
        raise ValueError('File exceeds 2 MB.')
    raw = upload.read(MAX_BYTES + 1).decode('utf-8-sig')
    if len(raw.encode('utf-8')) > MAX_BYTES:
        raise ValueError('File exceeds 2 MB.')
    reader = csv.DictReader(io.StringIO(raw, newline=''), strict=True)
    if reader.fieldnames != list(HEADERS):
        raise ValueError('CSV requires exactly these columns in order: ' + ', '.join(HEADERS))
    rows, seen = [], set()
    for line, raw_row in enumerate(reader, 2):
        if line > MAX_ROWS + 1:
            raise ValueError(f'No more than {MAX_ROWS} rows per file.')
        if None in raw_row or any(v is None for v in raw_row.values()):
            raise ValueError(f'Row {line}: column count mismatch.')
        row = {k: v.strip() for k,v in raw_row.items()}
        sku, title, stock, cost, size = (row[key] for key in HEADERS)
        if not sku or len(sku)>120 or sku.casefold() in seen:
            raise ValueError(f'Row {line}: missing, oversized or duplicate supplier SKU.')
        seen.add(sku.casefold())
        if not title or len(title)>254 or len(size)>100:
            raise ValueError(f'Row {line}: missing or oversized title/package size.')
        if stock and (not re.fullmatch(r'\d{1,10}',stock) or int(stock)>1000000000):
            raise ValueError(f'Row {line}: invalid stock.')
        if cost and not re.fullmatch(r'\d{1,10}(\.\d{1,2})?',cost):
            raise ValueError(f'Row {line}: invalid SEK cost; use decimal point, no currency symbol.')
        rows.append(dict(supplier_sku=sku,title=title,supplier_stock=int(stock) if stock else None,
                         supplier_cost_sek=Decimal(cost) if cost else None,package_size=size))
    if not rows:
        raise ValueError('CSV is empty.')
    return rows


def import_supplier_csv(modeladmin, request):
    if not (request.user.is_staff and request.user.has_perm('products.add_supplierlisting')
            and request.user.has_perm('products.change_supplierlisting')
            and request.user.has_perm('products.view_supplier')):
        raise PermissionDenied
    form = SupplierImportForm(request.POST or None, request.FILES or None)
    preview, report = [], None
    if request.method == 'POST' and form.is_valid():
        try:
            rows = parse_supplier_csv(form.cleaned_data['catalogue'])
            supplier = form.cleaned_data['supplier']
            preview = rows[:25]
            if form.cleaned_data['apply_changes']:
                created = changed = 0
                with transaction.atomic():
                    Supplier.objects.select_for_update().get(pk=supplier.pk)
                    # Preserve existing product links. Review is reset only when metadata changes.
                    for data in rows:
                        sku = data['supplier_sku']
                        if SupplierListing.objects.filter(supplier=supplier,supplier_sku__iexact=sku).exclude(supplier_sku=sku).exists():
                            raise ValueError(f'Case conflict for supplier SKU {sku}; review the existing record.')
                        obj, new = SupplierListing.objects.select_for_update().get_or_create(
                            supplier=supplier, supplier_sku=sku, defaults={**data, 'last_feed_update':timezone.now()})
                        if new:
                            created += 1
                        else:
                            metadata_changed = any(getattr(obj, key) != data[key] for key in ('title','package_size'))
                            for key,value in data.items():
                                setattr(obj,key,value)
                            if metadata_changed:
                                obj.reviewed=False
                            obj.last_feed_update=timezone.now()
                            obj.save(update_fields=['title','package_size','supplier_stock','supplier_cost_sek','reviewed','last_feed_update','updated_at'])
                            changed += 1
                report = f'Staged {created} new and refreshed {changed} supplier listings. Shop stock and prices unchanged.'
                messages.success(request, report)
            else:
                report = f'Validated {len(rows)} rows; first {len(preview)} shown. Nothing saved.'
        except (ValueError, UnicodeError, csv.Error) as exc:
            form.add_error('catalogue', str(exc))
    return render(request,'admin/products/supplierlisting/import.html',{
        **modeladmin.admin_site.each_context(request), 'title':'Stage supplier catalogue',
        'opts':modeladmin.model._meta,'form':form,'preview':preview,'report':report,
    })
