from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Campaign, Content, DailyMetric, Platform
from .reporting import marketing_report


class MarketingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = get_user_model().objects.create_superuser('marketing-owner', 'owner@example.invalid', 'test-only')
        cls.facebook = Platform.objects.get(name='Facebook')
        cls.email = Platform.objects.get(name='Email')
        cls.today = timezone.localdate()
        cls.campaign = Campaign.objects.create(name='Winter campaign', start_date=cls.today)

    def report(self, **filters):
        request = RequestFactory().get('/', filters)
        request.user = self.admin
        return marketing_report(request)

    def test_platform_defaults_and_additional_platform(self):
        self.assertEqual(set(Platform.objects.values_list('name', flat=True)), {'Facebook', 'Instagram', 'Email'})
        self.client.force_login(self.admin)
        response = self.client.post(reverse('admin:marketing_platform_add'), {
            'name': 'LinkedIn', 'kind': 'social', 'active': 'on', '_save': 'Save',
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Platform.objects.filter(name='LinkedIn').exists())

    def test_totals_do_not_double_count_campaign_data(self):
        DailyMetric.objects.create(platform=self.facebook, date=self.today, impressions=100, followers=20)
        DailyMetric.objects.create(platform=self.facebook, date=self.today - timedelta(days=1), impressions=0, followers=19)
        DailyMetric.objects.create(platform=self.facebook, date=self.today, campaign=self.campaign, impressions=30)
        DailyMetric.objects.create(platform=self.email, date=self.today, emails_delivered=50)
        report = self.report(period=7)
        chart = next(c for c in report['charts'] if c['field'] == 'impressions')
        self.assertEqual(chart['total'], 100)
        self.assertEqual([p['value'] for p in chart['points']][-3:], [None, 0, 100])
        facebook = next(row for row in report['breakdown'] if row['platform__name'] == 'Facebook')
        self.assertEqual(facebook['followers']['followers'], 20)
        report = self.report(campaign=self.campaign.pk, platform=self.facebook.pk, period=7)
        self.assertEqual(report['charts'][0]['total'], 30)
        self.assertEqual(report['report_count'], 1)

    def test_metric_validation(self):
        for values in ({}, {'emails_delivered': 5}, {'campaign': self.campaign, 'followers': 3},
                       {'impressions': 1, 'date': self.today + timedelta(days=1)}):
            with self.subTest(values=values), self.assertRaises(ValidationError):
                DailyMetric(platform=self.facebook, **values).full_clean()
        DailyMetric.objects.create(platform=self.facebook, date=self.today, impressions=1)
        with self.assertRaises(ValidationError):
            DailyMetric(platform=self.facebook, date=self.today, impressions=2).full_clean()

    def test_dashboard_permissions_and_real_graphs(self):
        url = reverse('admin:marketing_analytics')
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(url), 'No recorded performance')
        DailyMetric.objects.create(platform=self.facebook, impressions=100)
        response = self.client.get(url, {'period': '7'})
        self.assertContains(response, 'Performance graphs')
        self.assertContains(response, 'Not reported')
        self.assertContains(response, '100')
        self.assertContains(response, 'aria-current="page">Analytics Dashboard')
        user = get_user_model().objects.create_user('metric-viewer', password='test-only', is_staff=True)
        self.client.force_login(user)
        self.assertEqual(self.client.get(url).status_code, 403)
        user.user_permissions.add(Permission.objects.get(content_type__app_label='marketing', codename='view_dailymetric'))
        self.client.force_login(user)
        self.assertContains(self.client.get(url), 'Performance graphs')
        self.assertNotContains(self.client.get(url), 'Content review &amp; planner')

    def test_campaign_actions_and_content_approval(self):
        self.client.force_login(self.admin)
        campaign_url = reverse('admin:marketing_campaign_changelist')
        response = self.client.post(campaign_url, {'action': 'start_campaigns', '_selected_action': [self.campaign.pk], 'index': 0})
        self.assertEqual(response.status_code, 302)
        self.campaign.refresh_from_db()
        self.assertEqual(self.campaign.status, Campaign.Status.ACTIVE)
        item = Content.objects.create(platform=self.facebook, campaign=self.campaign, title='AI post', body='Draft', origin='local_ai')
        content_url = reverse('admin:marketing_content_changelist')
        self.assertContains(self.client.get(content_url, {'platform__kind__exact': 'social'}), 'AI post')
        self.assertNotContains(self.client.get(content_url, {'platform__kind__exact': 'email'}), 'AI post')
        self.client.post(content_url, {'action': 'approve_drafts', '_selected_action': [item.pk], 'index': 0})
        item.refresh_from_db()
        self.assertEqual(item.status, Content.Status.APPROVED)
        self.assertIsNone(item.published_at)

    def test_add_only_ai_account_cannot_bypass_human_review(self):
        user = get_user_model().objects.create_user('ai-drafts', password='test-only', is_staff=True)
        user.user_permissions.add(*Permission.objects.filter(content_type__app_label='marketing',
                                codename__in=['add_content', 'view_platform', 'view_campaign']))
        self.client.force_login(user)
        response = self.client.post(reverse('admin:marketing_content_add'), {
            'platform': self.facebook.pk, 'title': 'New AI draft', 'body': 'Suggestion',
            'origin': 'local_ai', 'status': 'published', 'published_at': '2020-01-01 10:00',
            '_save': 'Save',
        })
        self.assertEqual(response.status_code, 302)
        item = Content.objects.get(title='New AI draft')
        self.assertEqual(item.status, Content.Status.DRAFT)
        self.assertIsNone(item.published_at)
