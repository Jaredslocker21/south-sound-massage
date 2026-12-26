"""Delete only explicitly tagged public Stripe sandbox orders, never real sales."""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from checkout.models import Order, PUBLIC_TEST_ORDER_PREFIX


class Command(BaseCommand):
    help = 'Preview tagged sandbox orders. Use --confirm to remove them after testing is disabled.'

    def add_arguments(self, parser):
        parser.add_argument('--confirm', action='store_true')

    def handle(self, *args, **options):
        with transaction.atomic():
            orders = Order.objects.filter(order_number__startswith=PUBLIC_TEST_ORDER_PREFIX)
            count = orders.count()
            self.stdout.write(f'Tagged sandbox orders: {count}')
            if not options['confirm']:
                self.stdout.write('Dry run. No orders deleted.')
                return
            if settings.PUBLIC_CHECKOUT_TEST_MODE:
                raise CommandError('Disable public checkout test mode before deleting orders.')
            # The tag is assigned by the server before order creation, never by checkout input.
            orders.delete()
            self.stdout.write(self.style.SUCCESS(f'Deleted {count} tagged sandbox orders and their line items.'))
