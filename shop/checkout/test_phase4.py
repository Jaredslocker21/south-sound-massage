from decimal import Decimal
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.urls import get_script_prefix, reverse, set_script_prefix
from products.models import Product
from .payment_service import CheckoutError, cart_snapshot
from .views import _payment_mode


@override_settings(PUBLIC_HOSTING=False, STRIPE_CURRENCY='sek',
    STRIPE_PUBLIC_KEY='pk_test_example', STRIPE_SECRET_KEY='sk_test_example',
    STRIPE_WH_SECRET='whsec_example')
class Phase4PaymentTests(TestCase):
    def test_minimum_sek_total(self):
        service = Product.objects.create(name='Small service', price=Decimal('1.00'),
            fulfillment_type='service', inventory=3, description='Example', alt_tag='Test')
        with self.assertRaisesMessage(CheckoutError, 'minimum checkout total'):
            cart_snapshot({str(service.pk): 1})
        self.assertEqual(cart_snapshot({str(service.pk): 3})[-1], Decimal('3.00'))

    @override_settings(PUBLIC_HOSTING=True)
    def test_public_hosting_rejects_test_keys(self):
        self.assertIsNone(_payment_mode())

    @override_settings(PUBLIC_HOSTING=True, STRIPE_PUBLIC_KEY='pk_live_example',
                       STRIPE_SECRET_KEY='sk_live_example')
    def test_production_accepts_matching_live_key_types(self):
        self.assertEqual(_payment_mode(), 'live')

    @patch('checkout.views.stripe.PaymentIntent.create')
    def test_guest_service_checkout_signin_keeps_next(self, create):
        service = Product.objects.create(name='Service', price=Decimal('200.00'),
            fulfillment_type='service', inventory=3, description='Example', alt_tag='Test')
        session = self.client.session
        session['cart'] = {str(service.pk): 1}
        session.save()
        create.return_value = SimpleNamespace(client_secret='pi_example_secret_example')
        response = self.client.get(reverse('checkout'))
        self.assertContains(response, f'{reverse("account_login")}?next={reverse("checkout")}')
        self.assertEqual(str(response.context['order_form'].initial['country']), 'SE')

    def test_preflight_has_no_keys_or_api_calls(self):
        out = StringIO()
        with patch('stripe.Account.retrieve') as retrieve:
            call_command('payment_preflight', stdout=out)
        retrieve.assert_not_called()
        self.assertIn('Payment mode: test', out.getvalue())
        for key in ('pk_test_example', 'sk_test_example', 'whsec_example'):
            self.assertNotIn(key, out.getvalue())
        with self.assertRaises(CommandError):
            call_command('payment_preflight', require_live=True, stdout=StringIO())

    @override_settings(PUBLIC_HOSTING=True, FORCE_SCRIPT_NAME='/shop', DEBUG=False,
                       SECURE_SSL_REDIRECT=True, STRIPE_PUBLIC_KEY='pk_live_example',
                       STRIPE_SECRET_KEY='sk_live_example')
    @patch('stripe.PaymentIntent.create')
    @patch('stripe.WebhookEndpoint.list')
    @patch('stripe.Account.retrieve')
    def test_live_preflight_verifies_capabilities_and_endpoint_without_charging(self, account, endpoints, create):
        from .management.commands.payment_preflight import EVENTS, LIVE_ENDPOINT
        previous = get_script_prefix()
        set_script_prefix('/shop/')
        self.addCleanup(set_script_prefix, previous)
        account.return_value = {'country': 'SE', 'default_currency': 'sek',
                                'charges_enabled': True, 'payouts_enabled': True}
        endpoint = {'url': LIVE_ENDPOINT, 'livemode': True, 'status': 'enabled',
                    'enabled_events': list(EVENTS)}
        endpoints.return_value.auto_paging_iter.return_value = iter([endpoint])
        out = StringIO()
        call_command('payment_preflight', require_live=True, stripe=True, stdout=out)
        self.assertIn('Live webhook configuration: ready', out.getvalue())
        create.assert_not_called()
        account.assert_called_once()
        # Missing events or a disabled endpoint are reportable release blockers.
        endpoints.return_value.auto_paging_iter.return_value = iter([{**endpoint, 'status': 'disabled'}])
        with self.assertRaises(CommandError):
            call_command('payment_preflight', require_live=True, stripe=True, stdout=StringIO())
        create.assert_not_called()
