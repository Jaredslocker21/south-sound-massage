"""Regression coverage for the production /shop mount and private key sources."""
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit

from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import call_command
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.urls import get_script_prefix, set_script_prefix

from .stripe_configuration import load_stripe_configuration
from products.models import Product
from profiles.models import UserProfile
from decimal import Decimal


@override_settings(
    PUBLIC_HOSTING=True, FORCE_SCRIPT_NAME='/shop', DEBUG=False,
    SECURE_SSL_REDIRECT=True, SESSION_COOKIE_SECURE=True, CSRF_COOKIE_SECURE=True,
    SESSION_COOKIE_PATH='/shop/', CSRF_COOKIE_PATH='/shop/',
    PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'],
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    DEFAULT_FROM_EMAIL='shop@example.invalid',
    ACCOUNT_RATE_LIMITS=False,
)
class ShopRedirectTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(
            username='phase4customer', email='phase4@example.invalid',
            password='Example-Password-27')
        EmailAddress.objects.create(user=cls.user, email=cls.user.email,
                                    verified=True, primary=True)

    def setUp(self):
        previous = get_script_prefix()
        set_script_prefix('/shop/')
        self.addCleanup(set_script_prefix, previous)

    def get(self, path, data=None):
        return self.client.get(path, data or {}, secure=True, HTTP_HOST='southsoundmassage.se',
                               SCRIPT_NAME='/shop')

    def login(self, target=None):
        data = {'login': self.user.username, 'password': 'Example-Password-27'}
        if target is not None:
            data['next'] = target
        return self.client.post('/accounts/login/', data, secure=True,
                                HTTP_HOST='southsoundmassage.se', SCRIPT_NAME='/shop')

    def test_guest_protected_pages_return_to_shop_login(self):
        for path in ('/profile/', '/community/my-profile/'):
            with self.subTest(path=path):
                response = self.get(path)
                self.assertEqual(response.status_code, 302)
                location = urlsplit(response['Location'])
                self.assertEqual(location.path, '/shop/accounts/login/')
                self.assertEqual(parse_qs(location.query)['next'], ['/shop' + path])

    def test_admin_create_and_reset_password_actually_authenticate(self):
        admin = get_user_model().objects.create_superuser(
            username='phase4admin', email='admin@example.invalid',
            password='Example-Password-27')
        self.client.force_login(admin)
        kwargs = {'secure': True, 'HTTP_HOST': 'southsoundmassage.se', 'SCRIPT_NAME': '/shop'}
        response = self.client.post('/admin/auth/user/add/', {
            'username': 'DEMOUSER', 'usable_password': 'true',
            'password1': 'Example-Password-27', 'password2': 'Example-Password-27',
            '_save': 'Save',
        }, **kwargs)
        self.assertEqual(response.status_code, 302)
        created = get_user_model().objects.get(username='DEMOUSER')
        self.assertTrue(created.check_password('Example-Password-27'))
        created.email = 'demouser@example.invalid'
        created.save()
        # The admin password form must use Django's safe set_password machinery.
        response = self.client.post(f'/admin/auth/user/{created.pk}/password/', {
            'usable_password': 'true', 'password1': 'New-Example-Password-28',
            'password2': 'New-Example-Password-28', '_save': 'Save',
        }, **kwargs)
        self.assertEqual(response.status_code, 302)
        created.refresh_from_db()
        self.assertTrue(created.check_password('New-Example-Password-28'))
        self.assertFalse(created.check_password('Example-Password-27'))
        self.client.logout()
        # Test fixture represents a customer who has confirmed the address.
        EmailAddress.objects.create(user=created, email=created.email, verified=True, primary=True)
        for identifier in ('DEMOUSER', created.email):
            self.client.logout()
            response = self.client.post('/accounts/login/', {
                'login': identifier, 'password': 'New-Example-Password-28',
            }, **kwargs)
            self.assertEqual(response['Location'], '/shop/profile/')

    def test_admin_created_customer_email_login(self):
        # Equivalent to an admin-created local-password user with a verified email.
        response = self.client.post('/accounts/login/', {
            'login': self.user.email, 'password': 'Example-Password-27'},
            secure=True, HTTP_HOST='southsoundmassage.se', SCRIPT_NAME='/shop')
        self.assertEqual(response['Location'], '/shop/profile/')

    def test_new_admin_user_requires_verification_not_password_bypass(self):
        user = get_user_model().objects.create_user(
            username='newcustomer', email='newcustomer@example.invalid',
            password='Example-Password-27')
        self.assertTrue(user.check_password('Example-Password-27'))
        self.assertTrue(UserProfile.objects.filter(user=user).exists())
        response = self.client.post('/accounts/login/', {
            'login': user.username, 'password': 'Example-Password-27'},
            secure=True, HTTP_HOST='southsoundmassage.se', SCRIPT_NAME='/shop')
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], '/shop/accounts/confirm-email/')
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('https://southsoundmassage.se/shop/accounts/confirm-email/', mail.outbox[0].body)
        self.assertFalse(EmailAddress.objects.filter(user=user, verified=True).exists())
        page = self.get('/accounts/confirm-email/')
        self.assertContains(page, 'allauth-form-inner-content')

    def test_incorrect_password_respects_authentication_policy(self):
        response = self.client.post('/accounts/login/', {
            'login': self.user.email, 'password': 'incorrect-password'},
            secure=True, HTTP_HOST='southsoundmassage.se', SCRIPT_NAME='/shop')
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_existing_user_without_profile_has_profile_repaired_on_save(self):
        UserProfile.objects.filter(user=self.user).delete()
        self.user.save()
        self.user.save()
        self.assertEqual(UserProfile.objects.filter(user=self.user).count(), 1)

    def test_account_preflight_does_not_show_password(self):
        out = StringIO()
        call_command('account_preflight', self.user.username, stdout=out)
        value = out.getvalue()
        self.assertIn('Usable password set: True', value)
        self.assertIn('User email verified: True', value)
        self.assertNotIn(self.user.password, value)
        self.assertNotIn(self.user.email, value)

    def test_login_and_logout_csrf_on_public_origin(self):
        client = Client(enforce_csrf_checks=True)
        kwargs = {'secure': True, 'HTTP_HOST': 'southsoundmassage.se',
                  'SCRIPT_NAME': '/shop', 'HTTP_ORIGIN': 'https://southsoundmassage.se'}
        response = client.get('/accounts/login/', **kwargs)
        self.assertEqual(response.status_code, 200)
        response = client.post('/accounts/login/', {
            'login': self.user.username, 'password': 'Example-Password-27',
            'csrfmiddlewaretoken': client.cookies['csrftoken'].value,
        }, **kwargs)
        self.assertEqual(response['Location'], '/shop/profile/')
        response = client.post('/accounts/logout/', {
            'csrfmiddlewaretoken': client.cookies['csrftoken'].value,
        }, **kwargs)
        self.assertEqual(response['Location'], '/shop/')

    def test_direct_login_goes_to_account(self):
        response = self.login()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], '/shop/profile/')

    def test_valid_next_survives_login(self):
        for target in ('/shop/checkout/', '/shop/community/my-profile/'):
            with self.subTest(target=target):
                self.client.logout()
                page = self.get('/accounts/login/', {'next': target})
                self.assertContains(page, f'value="{target}"')
                self.assertEqual(self.login(target)['Location'], target)

    def test_next_outside_shop_is_rejected(self):
        for target in ('/', '/massage-therapy.html', '/shopper/',
                       '/shop/../', '/shop/%2e%2e/', '//example.invalid/shop/',
                       'https://southsoundmassage.se/', 'https://example.invalid/shop/'):
            with self.subTest(target=target):
                self.client.logout()
                response = self.login(target)
                self.assertEqual(response['Location'], '/shop/profile/')

    def test_add_to_cart_redirect_cannot_leave_shop(self):
        product = Product.objects.create(name='Phase4 product', price=Decimal('20.00'),
            inventory=10, description='Example', alt_tag='Test')
        url = f'/cart/add/{product.pk}/'
        for target in ('/', '/massage-therapy.html', '/shop/../'):
            with self.subTest(target=target):
                response = self.client.post(url, {'quantity': 1, 'redirect_url': target},
                    secure=True, HTTP_HOST='southsoundmassage.se', SCRIPT_NAME='/shop')
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response['Location'].startswith('/shop/products/'))
        response = self.client.post(url, {'quantity': 1, 'redirect_url': '/shop/cart/'},
            secure=True, HTTP_HOST='southsoundmassage.se', SCRIPT_NAME='/shop')
        self.assertEqual(response['Location'], '/shop/cart/')

    def test_logout_returns_to_shop_home(self):
        self.client.force_login(self.user)
        response = self.client.post('/accounts/logout/', secure=True,
                                    HTTP_HOST='southsoundmassage.se', SCRIPT_NAME='/shop')
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], '/shop/')


class StripeConfigurationTests(SimpleTestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / '.local').mkdir()

    @staticmethod
    def values(mode):
        return {'STRIPE_PUBLIC_KEY': f'pk_{mode}_example',
                'STRIPE_SECRET_KEY': f'sk_{mode}_example',
                'STRIPE_WEBHOOK_SECRET': 'whsec_example'}

    def write(self, mode, values):
        (self.root / '.local' / f'stripe-{mode}.env').write_text(
            ''.join(f'{name}={value}\n' for name, value in values.items()))

    def test_private_files_are_separate(self):
        self.write('live', self.values('live'))
        self.assertEqual(load_stripe_configuration(self.root, False, {}).secret_key, '')
        self.write('test', self.values('test'))
        self.assertTrue(load_stripe_configuration(self.root, False, {}).secret_key.startswith('sk_test_'))
        self.assertTrue(load_stripe_configuration(self.root, True, {}).secret_key.startswith('sk_live_'))

    def test_environment_is_prioritized_as_one_set(self):
        self.write('live', self.values('live'))
        incomplete = {'STRIPE_PUBLIC_KEY': 'pk_live_example'}
        result = load_stripe_configuration(self.root, True, incomplete)
        self.assertEqual(result.secret_key, '')
        self.assertTrue(result.error)
        result = load_stripe_configuration(self.root, True, self.values('live'))
        self.assertEqual(result.source, 'process environment')
        self.assertEqual(result.webhook_secret, 'whsec_example')

    def test_conflicting_webhook_aliases_fail_closed(self):
        values = {**self.values('test'), 'STRIPE_WH_SECRET': 'whsec_different'}
        result = load_stripe_configuration(self.root, False, values)
        self.assertTrue(result.error)
        self.assertEqual(result.secret_key, '')
