from django.test import TestCase

# Create your tests here.

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.urls import reverse
from .models import Product


class ProductManagementTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.staff = User.objects.create_user(username='manager', password='example-test-password', is_staff=True)
        self.staff.user_permissions.add(Permission.objects.get(codename='change_product'))
        self.customer = User.objects.create_user(username='customer', password='example-test-password')
        self.product = Product.objects.create(name='Bench Paper', sku='BP-1', price='99.00', inventory=12, description='Paper', alt_tag='Paper')
        self.url = reverse('manage_products')
        self.stock_url = reverse('update_stock', args=[self.product.pk])

    def test_dashboard_and_search(self):
        self.client.force_login(self.staff)
        response = self.client.get(self.url, {'q': 'BP-1'})
        self.assertContains(response, 'Bench Paper')
        self.assertContains(response, 'Product Management')
        self.assertNotContains(response, '+ Add product')
        self.assertContains(self.client.get(self.url, {'q': 'unmatched'}), 'No products match')

    def test_non_staff_cannot_access_or_update(self):
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.post(self.stock_url, {'inventory': 8, 'previous_inventory': 12}).status_code, 403)
        self.product.refresh_from_db()
        self.assertEqual(self.product.inventory, 12)

    def test_update_stock_only(self):
        self.client.force_login(self.staff)
        response = self.client.post(self.stock_url, {'inventory': 8, 'previous_inventory': 12})
        self.assertRedirects(response, self.url)
        self.product.refresh_from_db()
        self.assertEqual(self.product.inventory, 8)
        self.assertEqual(str(self.product.price), '99.00')

    def test_invalid_or_stale_stock_rejected(self):
        self.client.force_login(self.staff)
        for data in ({'inventory': -1, 'previous_inventory': 12}, {'inventory': 3, 'previous_inventory': 11}):
            self.client.post(self.stock_url, data)
            self.product.refresh_from_db()
            self.assertEqual(self.product.inventory, 12)
        self.assertEqual(self.client.get(self.stock_url).status_code, 405)

    def test_zero_price_cannot_set_positive_stock(self):
        self.client.force_login(self.staff)
        Product.objects.filter(pk=self.product.pk).update(price=0, inventory=0)
        self.client.post(self.stock_url, {'inventory': 7, 'previous_inventory': 0})
        self.product.refresh_from_db()
        self.assertEqual(self.product.inventory, 0)
