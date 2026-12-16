from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.test import TestCase
from django.urls import reverse


class AdminThemeTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser(
            username='admin-theme-test', email='admin@example.invalid',
            password='local-test-only-password')

    def test_login_has_brand_and_styles(self):
        response = self.client.get(reverse('admin:login'))
        self.assertContains(response, 'SOUTH SOUND')
        self.assertContains(response, 'south-sound-admin.css')
        self.assertIsNotNone(finders.find('css/south-sound-admin.css'))

    def test_index_preserves_admin_modules_and_shortcuts(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse('admin:index'))
        self.assertContains(response, 'SOUTH SOUND')
        self.assertContains(response, reverse('admin:products_product_changelist'))
        self.assertContains(response, reverse('admin:checkout_order_changelist'))
        self.assertContains(response, 'Recent actions')

    def test_product_list_retains_import_and_image_upload(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse('admin:products_product_changelist'))
        self.assertContains(response, reverse('admin:products_product_bulk_import'))
        self.assertContains(response, reverse('admin:products_product_image_upload'))
        self.assertContains(response, 'south-sound-admin.css')
