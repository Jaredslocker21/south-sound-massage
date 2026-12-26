from django.test import TestCase

# Create your tests here.


from io import BytesIO
from tempfile import TemporaryDirectory

from PIL import Image
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse

from .models import Offers


class MarketingAdminTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_superuser(
            'marketing-admin', 'marketing@example.invalid', 'test-local-only'
        )
        self.media = TemporaryDirectory()
        self.addCleanup(self.media.cleanup)
        self.settings = override_settings(MEDIA_ROOT=self.media.name)
        self.settings.enable()
        self.addCleanup(self.settings.disable)
        self.client.force_login(self.user)

    def image_upload(self, name='test-banner.png'):
        output = BytesIO()
        Image.new('RGB', (160, 100), 'navy').save(output, format='PNG')
        return SimpleUploadedFile(name, output.getvalue(), content_type='image/png')

    def make_set(self, **kwargs):
        return Offers.objects.create(
            caption1=kwargs.pop('caption1', 'Winter wellness'),
            caption2=kwargs.pop('caption2', 'Therapist essentials'),
            caption3=kwargs.pop('caption3', 'Everyday care'),
            **kwargs
        )

    def test_list_previews_and_search(self):
        first = self.make_set(slider_img1=self.image_upload())
        self.make_set(caption1='Summer')
        url = reverse('admin:offers_offers_changelist')
        response = self.client.get(url, {'q': 'Winter'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['cl'].result_count, 1)
        self.assertContains(response, 'Winter wellness')
        self.assertContains(response, 'Therapist essentials')
        self.assertContains(response, 'Everyday care')
        self.assertContains(response, 'data-banner-slot="1"')
        self.assertContains(response, 'data-banner-slot="2"')
        self.assertContains(response, 'data-banner-slot="3"')
        self.assertContains(response, 'css/admin/marketing.css')
        self.assertContains(response, reverse(
            'admin:offers_offers_banner_preview', args=[first.pk, 1]))
        self.assertContains(response, 'does not change or publish the storefront')
        self.assertContains(response, 'id="changelist-search"')
        self.assertContains(response, 'id="result_list"')

    def test_empty_state(self):
        response = self.client.get(reverse('admin:offers_offers_changelist'))
        self.assertContains(response, 'Create your first banner set')
        self.assertContains(response, reverse('admin:offers_offers_add'))

    def test_edit_page_keeps_native_form_and_saves(self):
        banner = self.make_set(slider_img1=self.image_upload())
        url = reverse('admin:offers_offers_change', args=[banner.pk])
        response = self.client.get(url)
        self.assertContains(response, 'ssm-marketing-editor')
        self.assertContains(response, 'js/admin/marketing-preview.js')
        self.assertContains(response, 'id_slider_img1')
        self.assertContains(response, 'id_caption3')
        self.assertContains(response, 'data-banner-slot="3"')
        self.assertContains(response, 'csrfmiddlewaretoken')
        response = self.client.post(url, {
            'caption1': 'Revised', 'caption2': 'Second', 'caption3': 'Third',
            '_save': 'Save',
        })
        self.assertEqual(response.status_code, 302)
        banner.refresh_from_db()
        self.assertEqual(banner.caption1, 'Revised')
        self.assertTrue(banner.slider_img1)

    def test_preview_serves_any_set_with_model_permission(self):
        self.make_set()
        second = self.make_set(slider_img2=self.image_upload('second.png'))
        url = reverse('admin:offers_offers_banner_preview', args=[second.pk, 2])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'image/png')
        self.assertEqual(response['X-Content-Type-Options'], 'nosniff')
        self.assertTrue(b''.join(response.streaming_content).startswith(b'\x89PNG'))
        response.close()
        self.assertEqual(self.client.get(reverse(
            'admin:offers_offers_banner_preview', args=[second.pk, 9])).status_code, 404)
        self.assertEqual(self.client.get(reverse(
            'admin:offers_offers_banner_preview', args=[second.pk, 1])).status_code, 404)
        self.assertEqual(self.client.post(url).status_code, 405)

        viewer = get_user_model().objects.create_user(
            'marketing-viewer', password='test-local-only', is_staff=True)
        self.client.force_login(viewer)
        self.assertEqual(self.client.get(url).status_code, 403)
        viewer.user_permissions.add(Permission.objects.get(
            content_type__app_label='offers', codename='view_offers'))
        self.client.force_login(viewer)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        response.close()
        self.assertEqual(self.client.post(reverse(
            'admin:offers_offers_change', args=[second.pk]), {
            'caption1': 'Unauthorized', 'caption2': 'Second', 'caption3': 'Third',
            '_save': 'Save',
        }).status_code, 403)
        second.refresh_from_db()
        self.assertEqual(second.caption1, 'Winter wellness')

    def test_marketing_styles_do_not_load_on_shop(self):
        response = self.client.get(reverse('home'))
        self.assertNotContains(response, 'css/admin/marketing.css')
