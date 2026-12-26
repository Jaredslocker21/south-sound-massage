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

    def test_sidebar_removed_and_filters_precede_results(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse('admin:products_product_changelist'))
        self.assertContains(response, 'class="ssm-admin-nav"')
        self.assertNotContains(response, 'id="nav-sidebar"')
        self.assertNotContains(response, 'id="toggle-nav-sidebar"')
        html = response.content.decode()
        self.assertEqual(html.count('id="changelist-filter"'), 1)
        self.assertLess(html.index('id="changelist-search"'),
                        html.index('id="changelist-filter"'))
        self.assertLess(html.index('id="changelist-filter"'),
                        html.index('id="changelist-form"'))
        self.assertContains(response, 'Clear all filters', count=0)

    def test_business_labels_use_real_admin_links(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse('admin:index'))
        for label in ('Customer Enquiries', 'Promotional Banners',
                      'Product Reviews', 'Supplier Catalogue', 'Account Email Addresses'):
            self.assertContains(response, label)
        for url in ('admin:contact_contactform_changelist',
                    'admin:offers_offers_changelist',
                    'admin:reviews_reviews_changelist'):
            self.assertContains(response, reverse(url))
        self.assertContains(self.client.get(reverse('admin:offers_offers_changelist')),
                            '<h1>Promotional Banners</h1>', html=True)

    def test_staff_navigation_is_permission_filtered(self):
        from django.contrib.auth.models import Permission
        staff = get_user_model().objects.create_user(
            username='layout-staff', password='local-test-only', is_staff=True)
        staff.user_permissions.add(Permission.objects.get(codename='view_product'))
        self.client.force_login(staff)
        response = self.client.get(reverse('admin:index'))
        self.assertContains(response, reverse('admin:products_product_changelist'))
        self.assertNotContains(response, reverse('admin:checkout_order_changelist'))
        self.assertNotContains(response, reverse('admin:products_supplierlisting_changelist'))
        self.assertNotContains(response, 'Gross paid sales')

    def test_product_management_uses_admin_shell_not_shop_css(self):
        self.client.force_login(self.admin)
        for name in ('manage_products', 'add_product'):
            response = self.client.get(reverse(name))
            self.assertContains(response, 'south-sound-admin.css')
            self.assertContains(response, 'class="ssm-admin-nav"')
            self.assertNotContains(response, 'css/theme.css')
            self.assertNotContains(response, 'shop-header')

    def test_shop_does_not_load_admin_css(self):
        self.assertNotContains(self.client.get(reverse('home')),
                               'south-sound-admin.css')
