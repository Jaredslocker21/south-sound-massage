from decimal import Decimal
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.test import TestCase, RequestFactory
from django.urls import reverse
from checkout.models import Order, OrderLineItem
from products.models import Product, Category


class Stage3CompletionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.staff = User.objects.create_superuser('stage3-admin', 'admin@example.invalid', 'test-only-password')
        cls.customer = User.objects.create_user(username='stage3-customer')
        cls.category = Category.objects.create(name='massage', friendly_name='Massage')
        cls.product = Product.objects.create(name='Massage', sku='STAGE3-TEST', price=Decimal('200.00'), inventory=10, fulfillment_type='service', category=cls.category, description='Test massage', alt_tag='Test massage')
        cls.order = Order.objects.create(user_profile=cls.customer.userprofile, full_name='Test Buyer', email='buyer@example.invalid', phone_number='0701234567', country='SE', requires_shipping=False)
        cls.line = OrderLineItem.objects.create(order=cls.order, product=cls.product, quantity=2)

    def test_existing_order_customer_is_not_in_admin_form(self):
        request = RequestFactory().get('/')
        request.user = self.staff
        form = admin.site._registry[Order].get_form(request, self.order)
        self.assertNotIn('user_profile', form.base_fields)
        self.assertIn('user_profile', admin.site._registry[Order].get_readonly_fields(request, self.order))
        self.assertFalse(form.base_fields['street_address1'].required)
        bound = form(instance=self.order, data={
            'user_profile': self.staff.userprofile.pk, 'full_name': 'Test Buyer',
            'email': 'buyer@example.invalid', 'phone_number': '0701234567', 'country': 'SE',
        })
        self.assertTrue(bound.is_valid(), bound.errors)
        bound.save()
        self.order.refresh_from_db()
        self.assertEqual(self.order.user_profile_id, self.customer.userprofile.pk)
        self.client.force_login(self.staff)
        response = self.client.get(reverse('admin:checkout_order_change', args=[self.order.pk]))
        self.assertContains(response, 'Edit Order')
        self.assertNotContains(response, 'name="user_profile"')
        self.assertContains(response, 'STAGE3-TEST')

    def test_sale_controls_and_recent_orders_precede_chart(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse('admin:checkout_sales'))
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertLess(html.index('ssm-sales-status'), html.index('ssm-sales-metrics'))
        self.assertLess(html.index('ssm-sales-grid'), html.index('ssm-sales-chart-panel'))
        self.assertContains(response, 'Successful recorded refunds are included')

    def test_static_fallback_and_signature_links(self):
        self.assertIsNotNone(finders.find('design/product-placeholder.png'))
        response = self.client.get(reverse('product_detail', args=[self.product.pk]))
        self.assertContains(response, 'design/product-placeholder.png')
        self.assertContains(response, 'css/storefront-signature.css')
        self.assertContains(response, 'https://www.southsoundmassage.se/')
