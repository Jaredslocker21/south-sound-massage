"""Presentation regression checks; no changes to payment or model behaviour."""
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.test import TestCase
from django.urls import reverse

from checkout.forms import OrderForm
from profiles.forms import UserProfileForm
from products.models import Category, Product


class ReadabilityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.category = Category.objects.create(name='massage', friendly_name='Massage')
        cls.product = Product.objects.create(
            name='Example session', description='A sample product',
            price=Decimal('200.00'), inventory=100, units_per_pack=1,
            rating=Decimal('100.00'), category=cls.category, alt_tag='Example',
        )
        cls.admin = get_user_model().objects.create_superuser(
            'readability-admin', 'readability@example.invalid', 'test-only-password',
        )

    def test_product_metadata_and_quantity_labels(self):
        response = self.client.get(reverse('product_detail', args=[self.product.pk]))
        self.assertContains(response, '200.00 SEK')
        self.assertContains(response, 'In stock:')
        self.assertContains(response, '1 unit per pack')
        self.assertContains(response, 'aria-label="Increase quantity"')
        self.assertContains(response, f'for="quantity-{self.product.pk}"')
        self.assertContains(response, 'Rating unavailable')
        self.assertNotContains(response, '100.00 / 5')
        self.assertContains(response, 'css/shared-controls.css')

    def test_rating_valid_absent_or_invalid(self):
        url = reverse('product_detail', args=[self.product.pk])
        Product.objects.filter(pk=self.product.pk).update(rating=Decimal('4.25'))
        self.assertContains(self.client.get(url), '4.25 / 5')
        Product.objects.filter(pk=self.product.pk).update(rating=None)
        self.assertContains(self.client.get(url), 'No rating yet')
        Product.objects.filter(pk=self.product.pk).update(rating=Decimal('0.00'))
        self.assertContains(self.client.get(url), '0.00 / 5')

    def test_catalog_active_category_and_sort_label(self):
        response = self.client.get(reverse('products'), {'category': 'massage'})
        self.assertContains(response, 'for="sort-selector"')
        self.assertContains(response, '?category=massage" aria-current="page"')
        self.assertContains(response, 'Rating unavailable')
        self.assertNotContains(response, '100.00 / 5')

    def test_active_admin_section_and_shared_style(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse('admin:checkout_sales'))
        self.assertContains(response, 'ssm-admin-menu is-current')
        self.assertContains(response, f'href="{reverse("admin:checkout_sales")}" aria-current="page"')
        self.assertContains(response, 'south-sound-admin.css')
        self.assertIsNotNone(finders.find('css/shared-controls.css'))
        response = self.client.get(reverse('admin:products_product_changelist'))
        self.assertContains(response, f'href="{reverse("admin:products_product_changelist")}" aria-current="page"')
        self.assertContains(response, 'ssm-admin-menu is-current')

    def test_forms_keep_visible_labels(self):
        self.assertEqual(OrderForm().fields['full_name'].label, 'Full Name')
        self.assertEqual(OrderForm().fields['country'].label, 'Country')
        self.assertEqual(UserProfileForm().fields['default_country'].label, 'Country')
