from pathlib import Path
from tempfile import TemporaryDirectory
from django.core.exceptions import ImproperlyConfigured
from django.http import HttpResponse
from django.test import SimpleTestCase, RequestFactory, override_settings
from .public_checkout_test import load_public_checkout_test, PublicCheckoutTestHeaders


class PublicCheckoutTestConfigurationTests(SimpleTestCase):
    def test_explicit_config_test_only(self):
        with TemporaryDirectory() as root:
            directory = Path(root) / '.local'
            directory.mkdir()
            path = directory / 'public-checkout-test.env'
            self.assertIsNone(load_public_checkout_test(root, True))
            keys = ('STRIPE_PUBLIC_KEY=pk_test_example\n'
                    'STRIPE_SECRET_KEY=sk_test_example\n'
                    'STRIPE_WH_SECRET=whsec_example\n')
            path.write_text(keys)
            self.assertIsNone(load_public_checkout_test(root, False))
            self.assertEqual(load_public_checkout_test(root, True).public_key, 'pk_test_example')
            # The existing private file may still have the obsolete field.
            path.write_text(keys + 'SSM_PUBLIC_TEST_ACCESS_SECRET=legacy\n')
            self.assertEqual(load_public_checkout_test(root, True).public_key, 'pk_test_example')
            path.write_text(keys.replace('sk_test_', 'sk_live_'))
            with self.assertRaises(ImproperlyConfigured):
                load_public_checkout_test(root, True)

    @override_settings(PUBLIC_CHECKOUT_TEST_MODE=True)
    def test_normal_requests_reach_django_without_extra_password(self):
        middleware = PublicCheckoutTestHeaders(lambda r: HttpResponse('passed'))
        rf = RequestFactory()
        for request in (
            rf.get('/'), rf.get('/accounts/login/'), rf.post('/accounts/login/'),
            rf.get('/admin/'), rf.get('/checkout/'), rf.post('/checkout/'),
            rf.post('/checkout/wh/'),
        ):
            with self.subTest(path=request.path, method=request.method):
                response = middleware(request)
                self.assertEqual(response.status_code, 200)
                self.assertNotIn('WWW-Authenticate', response)
                self.assertEqual(response['Cache-Control'], 'private, no-store')
                self.assertEqual(response['X-Robots-Tag'], 'noindex, nofollow')

    @override_settings(PUBLIC_CHECKOUT_TEST_MODE=False)
    def test_normal_mode_does_not_change_headers(self):
        middleware = PublicCheckoutTestHeaders(lambda r: HttpResponse('passed'))
        response = middleware(RequestFactory().get('/'))
        self.assertNotIn('X-Robots-Tag', response)
        self.assertNotIn('Cache-Control', response)
