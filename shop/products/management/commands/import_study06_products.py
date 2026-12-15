import json
from decimal import Decimal, InvalidOperation
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from products.models import Product, Category

class Command(BaseCommand):
    help = 'Preview or add approved Study 06 products without modifying existing records.'
    def add_arguments(self, parser):
        parser.add_argument('catalog')
        parser.add_argument('--apply', action='store_true')
    def handle(self, *args, **opts):
        rows=json.loads(Path(opts['catalog']).read_text(encoding='utf-8'))
        pending=[]
        seen=set()
        for row in rows:
            sku=row['sku']; name=row['name']
            if sku in seen: raise CommandError('Duplicate SKU in catalog: '+sku)
            seen.add(sku)
            if Product.objects.filter(sku=sku).exists() or Product.objects.filter(name__iexact=name).exists():
                self.stdout.write('SKIP existing: '+name); continue
            if not row.get('approved'):
                self.stdout.write('DRAFT: '+name); continue
            try:
                price=Decimal(str(row['price']))
                if not price.is_finite() or not (0 < price <= 9999.99) or price != price.quantize(Decimal('.01')): raise ValueError()
            except (TypeError, ValueError, InvalidOperation): raise CommandError('Set a valid SEK price for '+name)
            if row.get('inventory',0)!=0: raise CommandError('Import starts with zero stock; set verified stock separately.')
            pending.append((row,price)); self.stdout.write('ADD: '+name)
        if opts['apply']:
            with transaction.atomic():
                for row,price in pending:
                    cat,_=Category.objects.get_or_create(name=row['category'],defaults={'friendly_name':row['category_label']})
                    Product.objects.create(category=cat,sku=row['sku'],name=row['name'],description=row['description'],price=price,inventory=0,alt_tag=row['name'])
        self.stdout.write(f'{len(pending)} approved additions; '+('applied' if opts['apply'] else 'preview only'))
