"""Read-only Stripe readiness checks. Never print keys or initiate a charge."""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.urls import reverse
import stripe

from checkout.payment_service import stripe_value
from checkout.views import _payment_mode

EVENTS = {
    'payment_intent.succeeded', 'payment_intent.payment_failed',
    'charge.refunded', 'refund.created', 'refund.updated', 'refund.failed',
}
LIVE_ENDPOINT = 'https://southsoundmassage.se/shop/checkout/wh/'


class Command(BaseCommand):
    help = 'Check payment configuration without creating a payment or changing any data.'

    def add_arguments(self, parser):
        parser.add_argument('--require-live', action='store_true',
                            help='Fail if production live checkout is not configured.')
        parser.add_argument('--stripe', action='store_true',
                            help='Read account and webhook configuration from the live Stripe API.')

    def handle(self, *args, **options):
        mode = _payment_mode()
        webhook_path = reverse('webhook')
        hosting = 'public Stripe sandbox (existing shop database)' if settings.PUBLIC_CHECKOUT_TEST_MODE else ('production' if settings.PUBLIC_HOSTING else 'development')
        self.stdout.write(f'Hosting: {hosting}')
        self.stdout.write(f'Credential source: {getattr(settings, "STRIPE_CONFIG_SOURCE", "settings")}')
        self.stdout.write(f'Payment mode: {mode or "disabled"}')
        self.stdout.write(f'Currency: {settings.STRIPE_CURRENCY.upper()}')
        self.stdout.write(f'Webhook path: {webhook_path}')
        for label, value in (
            ('Publishable key', settings.STRIPE_PUBLIC_KEY),
            ('Secret key', settings.STRIPE_SECRET_KEY),
            ('Webhook signing secret', settings.STRIPE_WH_SECRET),
        ):
            self.stdout.write(f'{label}: {"present" if value else "missing"}')
        error = getattr(settings, 'STRIPE_CONFIG_ERROR', '')
        if error and mode is None:
            self.stdout.write(self.style.WARNING(error))
        if settings.PUBLIC_HOSTING:
            self.stdout.write(f'Expected {mode or "live"} endpoint: {LIVE_ENDPOINT}')
        if options['require_live'] or options['stripe']:
            if mode != 'live' or settings.DEBUG or not settings.SECURE_SSL_REDIRECT or webhook_path != '/shop/checkout/wh/' or settings.STRIPE_CURRENCY.lower() != 'sek':
                raise CommandError('Live readiness check failed. Verify hosting and Stripe credentials.')
        if options['stripe']:
            stripe.api_key = settings.STRIPE_SECRET_KEY
            try:
                account = stripe.Account.retrieve()
                endpoints = list(stripe.WebhookEndpoint.list(limit=100).auto_paging_iter())
            except Exception:
                # The SDK exception can contain sensitive request details.
                raise CommandError('Stripe account/webhook read failed. Verify key permissions and connectivity.') from None
            charges = stripe_value(account, 'charges_enabled') is True
            payouts = stripe_value(account, 'payouts_enabled') is True
            self.stdout.write(f'Account country: {stripe_value(account, "country", "unknown")}')
            self.stdout.write(f'Default settlement currency: {stripe_value(account, "default_currency", "unknown")}')
            self.stdout.write(f'Charges enabled: {charges}')
            self.stdout.write(f'Payouts enabled: {payouts}')
            endpoint_ok = any(
                stripe_value(ep, 'url') == LIVE_ENDPOINT
                and stripe_value(ep, 'livemode') is True
                and stripe_value(ep, 'status') == 'enabled'
                and ('*' in (stripe_value(ep, 'enabled_events') or [])
                     or EVENTS.issubset(stripe_value(ep, 'enabled_events') or []))
                for ep in endpoints
            )
            self.stdout.write(f'Live webhook configuration: {"ready" if endpoint_ok else "not ready"}')
            if not (charges and payouts and endpoint_ok):
                raise CommandError('Stripe account or live webhook is not yet ready.')
            self.stdout.write('Signing-secret correspondence still requires a genuine signed event.')
        self.stdout.write('No payment created, no database writes, no secrets printed.')
