from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core import mail
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase, Client, override_settings
from django.urls import reverse
from products.models import Product
from .models import Order, OrderLineItem
from .payment_service import finalize_payment, CheckoutError, cart_snapshot


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
                   DEFAULT_FROM_EMAIL='test@example.invalid',
                   STRIPE_PUBLIC_KEY='pk_test_example', STRIPE_SECRET_KEY='sk_test_example',
                   STRIPE_WH_SECRET='whsec_example', STRIPE_CURRENCY='sek',
                   FREE_DELIVERY_THRESHOLD=50, STANDARD_DELIVERY_PERCENTAGE=10)
class ShopSafetyTests(TestCase):
    def setUp(self):
        self.product = Product.objects.create(name='Test oil', price=Decimal('80.00'),
            inventory=5, description='Test', alt_tag='Test oil')
        self.user = get_user_model().objects.create_user('buyer', password='testing-1234')
        self.other = get_user_model().objects.create_user('other', password='testing-1234')
        self.shipping = dict(full_name='Test Buyer', email='buyer@example.invalid',
            phone_number='0123456789', country='SE', postcode='12345',
            town_or_city='Lund', street_address1='Test street', street_address2='')

    def cart(self, quantity=2):
        session = self.client.session
        session['cart'] = {str(self.product.pk): quantity}
        session['checkout_client_secret'] = 'pi_example_secret_session'
        session['checkout_cart'] = session['cart']
        session.save()

    def intent(self, amount=16000, currency='sek', status='succeeded', pid='pi_example'):
        return SimpleNamespace(id=pid, amount=amount, amount_received=amount,
                               currency=currency, status=status,
                               client_secret=pid + '_secret_session')

    def order(self, **kwargs):
        data = dict(**self.shipping, stripe_pid='pi_example', original_cart='{}',
            payment_currency='sek', payment_status=Order.PaymentStatus.PENDING,
            order_total=Decimal('160'), grand_total=Decimal('160'))
        data.update(kwargs)
        order = Order.objects.create(**data)
        OrderLineItem.objects.bulk_create([OrderLineItem(order=order, product=self.product,
            quantity=2, lineitem_total=Decimal('160'))])
        return order

    def test_cart_post_only_and_invalid_quantity(self):
        url = reverse('add_to_cart', args=[self.product.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        for qty in ('-1', '0', 'abc', '100', '6'):
            self.client.post(url, {'quantity': qty})
            self.assertFalse(self.client.session.get('cart', {}))

    def test_cumulative_inventory_and_safe_redirect(self):
        url = reverse('add_to_cart', args=[self.product.pk])
        response = self.client.post(url, {'quantity': 4, 'redirect_url': 'https://example.invalid/'})
        self.assertTrue(response.url.startswith('/products/'))
        self.client.post(url, {'quantity': 2})
        self.assertEqual(self.client.session['cart'][str(self.product.pk)], 4)

    def test_removed_product_does_not_break_cart(self):
        self.cart()
        self.product.delete()
        self.assertEqual(self.client.get(reverse('view_cart')).status_code, 200)

    def test_cart_snapshot_rejects_bad_quantity(self):
        with self.assertRaises(CheckoutError):
            cart_snapshot({str(self.product.pk): -1})
        with self.assertRaises(CheckoutError):
            cart_snapshot({str(self.product.pk): 6})

    def test_order_history_and_success_are_private(self):
        order = self.order(user_profile=self.user.userprofile)
        history = reverse('order_history', args=[order.order_number])
        success = reverse('checkout_success', args=[order.order_number])
        self.assertEqual(self.client.get(history).status_code, 302)
        self.assertEqual(self.client.get(success).status_code, 404)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(history).status_code, 404)
        self.assertEqual(self.client.get(success).status_code, 404)
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(history).status_code, 200)
        self.assertEqual(self.client.get(success).status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.user_profile_id, self.user.userprofile.pk)

    def test_guest_order_only_visible_to_checkout_session(self):
        order = self.order()
        url = reverse('checkout_success', args=[order.order_number])
        self.assertEqual(self.client.get(url).status_code, 404)
        session = self.client.session
        session['checkout_orders'] = [order.order_number]
        session.save()
        self.assertEqual(self.client.get(url).status_code, 200)

    @patch('checkout.views._stripe_intent')
    def test_prepare_validates_session_and_creates_pending_order_once(self, retrieve):
        self.cart()
        retrieve.return_value = self.intent(status='requires_payment_method')
        url = reverse('cache_checkout_data')
        self.assertEqual(self.client.post(url, {**self.shipping, 'client_secret': 'pi_wrong_secret_fake'}).status_code, 409)
        retrieve.assert_not_called()
        payload = {**self.shipping, 'client_secret': 'pi_example_secret_session'}
        self.assertEqual(self.client.post(url, payload).status_code, 200)
        self.assertEqual(self.client.post(url, payload).status_code, 200)
        self.assertEqual(Order.objects.count(), 1)
        order = Order.objects.get()
        self.assertEqual(order.payment_status, Order.PaymentStatus.PENDING)
        self.assertEqual(order.grand_total, Decimal('160'))
        self.product.refresh_from_db()
        self.assertEqual(self.product.inventory, 5)

    @patch('checkout.views._stripe_intent')
    def test_prepare_rejects_incorrect_amount(self, retrieve):
        self.cart()
        retrieve.return_value = self.intent(amount=100, status='requires_payment_method')
        response = self.client.post(reverse('cache_checkout_data'), {**self.shipping, 'client_secret': 'pi_example_secret_session'})
        self.assertEqual(response.status_code, 409)
        self.assertFalse(Order.objects.exists())

    def test_paid_event_idempotent(self):
        order = self.order()
        with self.captureOnCommitCallbacks(execute=True):
            finalize_payment(self.intent())
            finalize_payment(self.intent())
        self.product.refresh_from_db()
        order.refresh_from_db()
        self.assertEqual(self.product.inventory, 3)
        self.assertEqual(order.payment_status, Order.PaymentStatus.PAID)
        self.assertEqual(len(mail.outbox), 1)

    def test_unpaid_intent_does_not_deduct_stock(self):
        order = self.order()
        finalize_payment(self.intent(status='processing'))
        order.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(order.payment_status, Order.PaymentStatus.PENDING)
        self.assertEqual(self.product.inventory, 5)

    def test_amount_mismatch_flagged(self):
        order = self.order()
        finalize_payment(self.intent(amount=100))
        order.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(order.payment_status, Order.PaymentStatus.REVIEW)
        self.assertEqual(self.product.inventory, 5)

    def test_stock_conflict_rolled_back_and_flagged(self):
        order = self.order()
        unavailable = Product.objects.create(name='Test towel', price=Decimal('20.00'),
            inventory=0, description='Test', alt_tag='Test towel')
        OrderLineItem.objects.bulk_create([OrderLineItem(order=order, product=unavailable,
            quantity=1, lineitem_total=Decimal('20'))])
        finalize_payment(self.intent())
        order.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(order.payment_status, Order.PaymentStatus.REVIEW)
        self.assertEqual(self.product.inventory, 5)

    def test_duplicate_payment_constraint_and_retained_historical_orders(self):
        self.order()
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.order()
        # Historical duplicate payment IDs are retained, not silently deleted.
        self.order(stripe_pid='pi_historical', payment_status=Order.PaymentStatus.LEGACY)
        self.order(stripe_pid='pi_historical', payment_status=Order.PaymentStatus.LEGACY)
        self.assertEqual(Order.objects.filter(stripe_pid='pi_historical').count(), 2)

    def test_delete_requires_post_and_permission_and_protects_history(self):
        url = reverse('delete_product', args=[self.product.pk])
        self.client.force_login(self.user)
        self.client.post(url)
        self.assertTrue(Product.objects.filter(pk=self.product.pk).exists())
        self.other.is_staff = True
        self.other.save()
        self.other.user_permissions.add(Permission.objects.get(codename='delete_product'))
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url).status_code, 405)
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.other)
        self.assertEqual(csrf_client.post(url).status_code, 403)
        self.order()
        self.client.post(url)
        self.assertTrue(Product.objects.filter(pk=self.product.pk).exists())
        with self.assertRaises(ProtectedError):
            self.product.delete()

    def test_invalid_webhook_signature(self):
        response = self.client.post(reverse('webhook'), data='{}', content_type='application/json',
            HTTP_STRIPE_SIGNATURE='invalid')
        self.assertEqual(response.status_code, 400)

    @patch('checkout.views.stripe.PaymentIntent.create')
    def test_checkout_renders_and_creates_server_amount(self, create):
        self.cart()
        create.return_value = self.intent(status='requires_payment_method')
        self.assertEqual(self.client.get(reverse('checkout')).status_code, 200)
        self.assertEqual(create.call_args.kwargs['amount'], 16000)

    def test_storefront_pages_render(self):
        for name in ('home', 'products', 'view_cart', 'delivery', 'privacy', 'terms'):
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)
        self.assertEqual(self.client.get(reverse('product_detail', args=[self.product.pk])).status_code, 200)

    @patch('checkout.views._stripe_intent')
    def test_prepare_rejects_cart_changed_since_display(self, retrieve):
        self.cart()
        session = self.client.session
        session['cart'] = {str(self.product.pk): 1}
        session.save()
        response = self.client.post(reverse('cache_checkout_data'), {**self.shipping, 'client_secret': 'pi_example_secret_session'})
        self.assertEqual(response.status_code, 409)
        retrieve.assert_not_called()

    def test_historical_order_view_does_not_clear_new_cart(self):
        order = self.order(user_profile=self.user.userprofile, payment_status=Order.PaymentStatus.PAID,
                           original_cart='{"%s": 2}' % self.product.pk)
        self.client.force_login(self.user)
        self.cart()
        session = self.client.session
        session['checkout_client_secret'] = 'pi_other_secret_test'
        session.save()
        self.assertEqual(self.client.get(reverse('checkout_success', args=[order.order_number])).status_code, 200)
        self.assertEqual(self.client.session.get('cart'), {str(self.product.pk): 2})

    def test_staff_permission_allows_product_edit_not_low_privilege_user(self):
        url = reverse('edit_product', args=[self.product.pk])
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(url).status_code, 302)
        self.other.is_staff = True
        self.other.save()
        self.other.user_permissions.add(Permission.objects.get(codename='change_product'))
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url).status_code, 200)
