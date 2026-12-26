from decimal import Decimal
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.urls import reverse

from checkout.models import Order
from checkout.payment_service import finalize_payment, CheckoutError
from checkout.templatetags.sales_dashboard import paid_orders
from products.models import Product


@override_settings(PUBLIC_HOSTING=True, PUBLIC_CHECKOUT_TEST_MODE=True,
    STRIPE_PUBLIC_KEY='pk_test_example', STRIPE_SECRET_KEY='sk_test_example',
    STRIPE_WH_SECRET='whsec_example', SECURE_SSL_REDIRECT=False,
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    DEFAULT_FROM_EMAIL='sandbox@example.invalid')
class SharedDatabaseTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user('sandbox_buyer', email='buyer@example.invalid')
        self.client.force_login(self.user)
        self.product = Product.objects.create(name='Service', price=Decimal('200.00'),
            fulfillment_type='service', inventory=3, description='Demo', alt_tag='Test')
        self.live_order = Order.objects.create(full_name='Real buyer', email='real@example.invalid',
            order_total=100, grand_total=100, payment_status='paid', payment_currency='sek',
            stripe_pid='pi_live_order')
        session = self.client.session
        session['cart'] = session['checkout_cart'] = {str(self.product.pk): 1}
        session['checkout_client_secret'] = 'pi_public_test_secret_demo'
        session.save()

    def prepare(self):
        intent = SimpleNamespace(id='pi_public_test', amount=20000, amount_received=20000,
                                 currency='sek', livemode=False, status='requires_payment_method')
        with patch('checkout.views._stripe_intent', return_value=intent):
            r = self.client.post(reverse('cache_checkout_data'), {
                'full_name':'Sandbox buyer', 'email':'buyer@example.invalid',
                'phone_number':'0701234567', 'country':'SE',
                'client_secret':'pi_public_test_secret_demo', 'save_info':'true'})
        self.assertEqual(r.status_code, 200, r.content)
        order = Order.objects.get(stripe_pid=intent.id)
        self.assertTrue(order.is_public_test)
        self.assertEqual(len(order.order_number), 32)
        self.assertFalse(order.save_delivery_info)
        intent.status = 'succeeded'
        return order, intent

    def test_test_payment_keeps_stock_and_reports_separate(self):
        order, intent = self.prepare()
        finalize_payment(intent)
        finalize_payment(intent)
        order.refresh_from_db(); self.product.refresh_from_db()
        self.assertEqual(order.payment_status, 'paid')
        self.assertEqual(self.product.inventory, 3)
        self.assertEqual(list(paid_orders()), [order])
        with override_settings(PUBLIC_CHECKOUT_TEST_MODE=False):
            self.assertEqual(list(paid_orders()), [self.live_order])
            self.assertNotContains(self.client.get(reverse('profile')), order.order_number)
        self.assertContains(self.client.get(reverse('checkout_success', args=[order.order_number])),
                            'Sandbox test order')

    def test_environment_mismatch_rejected(self):
        order, intent = self.prepare()
        intent.livemode = True
        with self.assertRaises(CheckoutError):
            finalize_payment(intent)
        intent.livemode = False
        with override_settings(PUBLIC_CHECKOUT_TEST_MODE=False):
            with self.assertRaises(CheckoutError):
                finalize_payment(intent)
        self.assertEqual(Order.objects.get(pk=order.pk).payment_status, 'pending')

    def test_cleanup_can_only_remove_test_orders_after_test_mode(self):
        order, intent = self.prepare()
        finalize_payment(intent)
        call_command('cleanup_test_orders', stdout=StringIO())
        self.assertTrue(Order.objects.filter(pk=order.pk).exists())
        with self.assertRaises(CommandError):
            call_command('cleanup_test_orders', confirm=True, stdout=StringIO())
        with override_settings(PUBLIC_CHECKOUT_TEST_MODE=False):
            call_command('cleanup_test_orders', confirm=True, stdout=StringIO())
        self.assertEqual(list(Order.objects.all()), [self.live_order])
        self.product.refresh_from_db()
        self.assertEqual(self.product.inventory, 3)

    def test_live_keys_never_enabled_in_public_test_mode(self):
        from checkout.views import _payment_mode
        self.assertEqual(_payment_mode(), 'test')
        with override_settings(STRIPE_PUBLIC_KEY='pk_live_example', STRIPE_SECRET_KEY='sk_live_example'):
            self.assertIsNone(_payment_mode())
