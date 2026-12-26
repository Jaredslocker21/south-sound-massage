"""Payment confirmation privacy and the complete named-account journey."""
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from allauth.account.models import EmailAddress
from checkout.models import Order, OrderLineItem
from products.models import Product


@override_settings(PUBLIC_HOSTING=False, PUBLIC_CHECKOUT_TEST_MODE=False,
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    DEFAULT_FROM_EMAIL='test@example.invalid', ACCOUNT_RATE_LIMITS=False,
    PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class CustomerJourneyTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.user = User.objects.create_user('customer01', 'buyer@example.invalid',
            'Sample-Password-27')
        cls.other = User.objects.create_user('customer02', 'other@example.invalid',
            'Sample-Password-27')
        cls.staff = User.objects.create_user('orderstaff', 'staff@example.invalid',
            'Sample-Password-27', is_staff=True)
        cls.order = Order.objects.create(user_profile=cls.user.userprofile,
            full_name='Customer Name', email=cls.user.email, phone_number='0701234567',
            country='SE', payment_status='paid', payment_currency='sek',
            order_total=Decimal('200'), grand_total=Decimal('200'), stripe_pid='pi_demo_paid',
            requires_shipping=False)
        product = Product.objects.create(name='Massage', price=Decimal('200'), inventory=10,
                                         fulfillment_type='service', description='Demo', alt_tag='Demo')
        OrderLineItem.objects.create(order=cls.order, product=product, quantity=1)

    def test_signup_preserves_separate_full_name_and_verification(self):
        response = self.client.post(reverse('account_signup'), {
            'username': 'jaredtest', 'email': 'new@example.invalid',
            'first_name':'Jared Robert', 'last_name':'Middle Calf',
            'password1':'Example-Password-27', 'password2':'Example-Password-27',
        })
        self.assertEqual(response.status_code, 302)
        user = get_user_model().objects.get(username='jaredtest')
        self.assertEqual(user.get_full_name(), 'Jared Robert Middle Calf')
        self.assertFalse(EmailAddress.objects.filter(user=user, verified=True).exists())
        self.assertEqual(len(mail.outbox), 1)

    def test_profile_name_edit_does_not_change_username_or_email(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse('profile'), {'section':'name',
            'first_name':'Jared Robert', 'last_name':'Middle Calf',
            'username':'malicious-change', 'email':'changed@example.invalid',
            'password':'not-a-password-update'})
        self.assertRedirects(response, reverse('profile'))
        self.user.refresh_from_db()
        self.assertEqual(self.user.get_full_name(), 'Jared Robert Middle Calf')
        self.assertEqual(self.user.username, 'customer01')
        self.assertEqual(self.user.email, 'buyer@example.invalid')
        self.assertTrue(self.user.check_password('Sample-Password-27'))
        page = self.client.get(reverse('community:profile'))
        self.assertContains(page, 'Public name or nickname')
        self.assertContains(page, 'Jared Robert Middle Calf')

    def test_print_confirmation_requires_owner_and_verified_order(self):
        url = reverse('payment_confirmation', args=[self.order.order_number])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.user)
        page = self.client.get(url)
        self.assertContains(page, 'Payment confirmation')
        self.assertContains(page, 'Print / Save PDF')
        self.assertContains(page, 'not a VAT invoice')
        self.assertContains(page, 'Massage')
        self.assertIn('no-store', page['Cache-Control'])
        Order.objects.filter(pk=self.order.pk).update(payment_status='pending')
        self.assertEqual(self.client.get(url).status_code, 404)
        success = self.client.get(reverse('checkout_success', args=[self.order.order_number]))
        self.assertNotContains(success, 'View / print payment confirmation')

    def test_guest_confirmation_requires_same_checkout_session(self):
        self.order.user_profile = None
        self.order.save(update_fields=['user_profile'])
        url = reverse('payment_confirmation', args=[self.order.order_number])
        self.assertEqual(self.client.get(url).status_code, 404)
        session = self.client.session
        session['checkout_orders'] = [self.order.order_number]
        session.save()
        self.assertContains(self.client.get(url), 'Print / Save PDF')

    def test_test_confirmation_has_clear_watermark_and_refund(self):
        self.client.force_login(self.user)
        self.order.order_number = Order.public_test_order_number()
        self.order.refunded_total = Decimal('50')
        self.order.save(update_fields=['order_number', 'refunded_total'])
        page = self.client.get(reverse('payment_confirmation', args=[self.order.order_number]))
        self.assertContains(page, 'SANDBOX — NO REAL PAYMENT OR FULFILLMENT')
        self.assertContains(page, '150.00 SEK')

    def test_admin_confirmation_checks_order_permission(self):
        url = reverse('admin:checkout_order_confirmation', args=[self.order.pk])
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.staff.user_permissions.add(Permission.objects.get(codename='view_order', content_type__app_label='checkout'))
        self.client.force_login(self.staff)
        self.assertContains(self.client.get(url), 'Print / Save PDF')
