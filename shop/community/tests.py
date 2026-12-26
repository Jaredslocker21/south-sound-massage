from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from .models import CommunityPost, CommunityReply, TherapistProfile


class CommunityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.alice = User.objects.create_user(username='alice', email='private-alice@example.com')
        cls.bob = User.objects.create_user(username='bob')
        cls.new = User.objects.create_user(username='new')
        cls.admin = User.objects.create_superuser(username='admin', email='admin@example.com')
        cls.staff = User.objects.create_user(username='staff', is_staff=True)
        cls.a = TherapistProfile.objects.create(user=cls.alice, display_name='Alice Therapist', specialty='sports',
            city='Lund', postal_code='222 11', approved=True, directory_visible=True)
        cls.b = TherapistProfile.objects.create(user=cls.bob, display_name='Bob Therapist', specialty='medical',
            city='Malmö', postal_code='214 20', approved=True)
        cls.post = CommunityPost.objects.create(author=cls.a, title='Open discussion', topic='discussion', body='Approved body', approved=True)
        cls.pending = CommunityPost.objects.create(author=cls.a, title='Private pending post', topic='practice', body='Held content')

    def test_public_directory_opt_in_and_postal(self):
        response = self.client.get(reverse('community:directory'), {'postal': '222 1'})
        self.assertContains(response, 'Alice Therapist')
        self.assertNotContains(response, 'Bob Therapist')
        self.assertNotContains(response, self.alice.email)
        self.assertEqual(self.a.postal_code, '22211')
        self.assertEqual(self.client.get(reverse('community:public_profile', args=[self.b.pk])).status_code, 404)
        self.assertContains(self.client.get(reverse('community:public_profile', args=[self.a.pk])), 'Alice Therapist')
        self.assertNotContains(self.client.get(reverse('home')), 'css/community.css')

    def test_authentication_and_pending(self):
        url = reverse('community:feed')
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.new)
        self.assertRedirects(self.client.get(url), reverse('community:profile'))
        fields = {'display_name': 'New Therapist', 'city': 'Lund', 'postal_code':'222-10', 'country': 'SE',
                  'specialty': 'sports', 'directory_visible': 'on'}
        self.assertRedirects(self.client.post(reverse('community:profile'), fields), reverse('community:profile'))
        profile = TherapistProfile.objects.get(user=self.new)
        self.assertFalse(profile.approved)
        self.assertEqual(profile.postal_code, '22210')
        self.assertNotContains(self.client.get(reverse('community:directory')), 'New Therapist')
        self.assertRedirects(self.client.get(url), reverse('community:profile'))

    def test_member_feed_and_post_moderation(self):
        self.client.force_login(self.bob)
        response = self.client.get(reverse('community:feed'))
        self.assertContains(response, 'Open discussion')
        self.assertNotContains(response, 'Private pending post')
        self.assertEqual(self.client.get(reverse('community:thread', args=[self.pending.pk])).status_code, 404)
        self.assertRedirects(self.client.post(reverse('community:feed'), {'title': 'New discussion', 'topic': 'discussion', 'body':'Hello'}), reverse('community:feed'))
        new = CommunityPost.objects.get(title='New discussion')
        self.assertFalse(new.approved)
        self.assertEqual(new.author, self.b)
        self.client.force_login(self.alice)
        self.assertContains(self.client.get(reverse('community:feed')), 'Private pending post')
        self.assertNotContains(self.client.get(reverse('community:feed')), 'New discussion')

    def test_like_reply_ownership(self):
        self.client.force_login(self.bob)
        like_url = reverse('community:toggle_like', args=[self.post.pk])
        self.assertEqual(self.client.get(like_url).status_code, 405)
        self.client.post(like_url)
        self.assertTrue(self.post.likes.filter(pk=self.b.pk).exists())
        self.client.post(like_url)
        self.assertFalse(self.post.likes.filter(pk=self.b.pk).exists())
        thread = reverse('community:thread', args=[self.post.pk])
        self.assertRedirects(self.client.post(thread, {'body':'Bob pending reply'}), thread)
        reply = CommunityReply.objects.get(body='Bob pending reply')
        self.assertFalse(reply.approved)
        self.assertContains(self.client.get(thread), 'Bob pending reply')
        self.assertEqual(self.client.post(reverse('community:delete_post', args=[self.post.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('community:edit_post', args=[self.post.pk])).status_code, 404)
        self.client.force_login(self.alice)
        self.assertNotContains(self.client.get(thread), 'Bob pending reply')
        self.assertEqual(self.client.post(reverse('community:delete_reply', args=[reply.pk])).status_code, 404)
        reply.approved = True
        reply.save()
        self.assertContains(self.client.get(thread), 'Bob pending reply')
        self.assertEqual(self.client.get(reverse('community:delete_post', args=[self.post.pk])).status_code, 405)

    def test_changed_profile_and_post_return_to_review(self):
        self.client.force_login(self.alice)
        self.client.post(reverse('community:edit_post', args=[self.post.pk]), {
            'title': 'Edited discussion', 'body': 'Edited', 'topic': 'discussion'})
        self.post.refresh_from_db()
        self.assertFalse(self.post.approved)
        fields = {'display_name':'Alice Changed', 'city':'Lund', 'postal_code':'22211', 'country':'SE', 'specialty':'sports'}
        self.client.post(reverse('community:profile'), fields)
        self.a.refresh_from_db()
        self.assertFalse(self.a.approved)
        self.assertEqual(self.a.display_name, 'Alice Changed')

    def test_private_photo_and_file_validation(self):
        storage = TherapistProfile._meta.get_field('photo').storage
        with TemporaryDirectory() as temp:
            # Patch the lazy filesystem location for this test without touching actual uploads.
            from unittest.mock import patch
            with patch.object(storage, 'location', temp):
                self.client.force_login(self.bob)
                buffer = BytesIO()
                Image.new('RGB', (12, 12), 'green').save(buffer, format='PNG')
                fields = {'display_name':'Bob Therapist', 'city':'Malmö', 'postal_code':'21420',
                          'country':'SE', 'specialty':'medical'}
                bad = SimpleUploadedFile('fake.png', b'not an image', content_type='image/png')
                self.assertContains(self.client.post(reverse('community:profile'), {**fields, 'photo':bad}), 'Upload a valid image')
                good = SimpleUploadedFile('portrait.png', buffer.getvalue(), content_type='image/png')
                self.client.post(reverse('community:profile'), {**fields, 'photo':good})
                self.b.refresh_from_db()
                self.assertTrue(self.b.photo)
                photo_url = reverse('community:photo', args=[self.b.pk])
                response = self.client.get(photo_url)
                self.assertEqual(response.status_code, 200)
                response.close()
                self.client.logout()
                self.assertEqual(self.client.get(photo_url).status_code, 404)
                self.client.force_login(self.alice)
                self.assertEqual(self.client.get(photo_url).status_code, 404)
                self.b.approved = True
                self.b.save()
                response = self.client.get(photo_url)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response['X-Content-Type-Options'], 'nosniff')
                response.close()
                self.client.logout()
                self.assertEqual(self.client.get(photo_url).status_code, 404)

    def test_admin_permissions_and_sales(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse('admin:checkout_sales')).status_code, 403)
        self.assertNotContains(self.client.get(reverse('admin:index')), 'Therapist profiles')
        self.staff.user_permissions.add(Permission.objects.get(codename='view_order'))
        response = self.client.get(reverse('admin:checkout_sales'))
        self.assertContains(response, 'Gross paid sales')
        self.assertNotContains(response, 'Therapist profiles')
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse('admin:index')), 'Accounts &amp; Community')
        self.assertContains(self.client.get(reverse('admin:community_therapistprofile_changelist')), 'Alice Therapist')
        self.assertEqual(self.client.get(reverse('admin:community_therapistprofile_change', args=[self.a.pk])).status_code, 200)
        self.assertContains(self.client.get(reverse('admin:index')), 'navigation.js')
