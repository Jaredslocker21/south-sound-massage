import base64
from pathlib import Path
from tempfile import TemporaryDirectory
from django.core.exceptions import ImproperlyConfigured
from django.http import HttpResponse
from django.test import SimpleTestCase, RequestFactory, override_settings
from .public_checkout_test import load_public_checkout_test, PublicCheckoutTestGate


class PublicCheckoutTestConfigurationTests(SimpleTestCase):
    def test_explicit_config_test_only(self):
        with TemporaryDirectory() as root:
            directory = Path(root) / '.local'
            directory.mkdir()
            path = directory / 'public-checkout-test.env'
            self.assertIsNone(load_public_checkout_test(root, True))
            path.write_text('SSM_PUBLIC_TEST_ACCESS_SECRET=' + 'a'*40 +
                            '\nSTRIPE_PUBLIC_KEY=pk_test_example\nSTRIPE_SECRET_KEY=sk_test_example\nSTRIPE_WH_SECRET=whsec_example\n')
            self.assertIsNone(load_public_checkout_test(root, False))
            config, access = load_public_checkout_test(root, True)
            self.assertEqual(config.public_key, 'pk_test_example')
            self.assertEqual(len(access), 40)
            path.write_text(path.read_text().replace('sk_test_', 'sk_live_'))
            with self.assertRaises(ImproperlyConfigured):
                load_public_checkout_test(root, True)

    @override_settings(PUBLIC_CHECKOUT_TEST_MODE=True, SSM_PUBLIC_TEST_ACCESS_SECRET='a'*40)
    def test_gate_requires_password_except_signed_webhook_path(self):
        gate = PublicCheckoutTestGate(lambda r: HttpResponse('passed'))
        rf = RequestFactory()
        self.assertEqual(gate(rf.get('/')).status_code, 401)
        self.assertEqual(gate(rf.get('/checkout/wh/')).status_code, 401)
        auth = 'Basic ' + base64.b64encode(('tester:'+'a'*40).encode()).decode()
        response = gate(rf.get('/', HTTP_AUTHORIZATION=auth))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Cache-Control'], 'private, no-store')
        self.assertEqual(gate(rf.post('/checkout/wh/')).status_code, 200)
