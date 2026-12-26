"""Explicit, access-controlled Stripe sandbox on the existing public shop DB."""
import base64
import binascii
import hmac
from pathlib import Path
import re

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.http import HttpResponse
from django.utils.cache import patch_vary_headers

from .stripe_configuration import _configuration


def load_public_checkout_test(repo_root, public_hosting):
    if not public_hosting:
        return None
    path = Path(repo_root) / '.local' / 'public-checkout-test.env'
    if path.is_symlink() or path.parent.is_symlink():
        raise ImproperlyConfigured('Refusing symlinked public checkout test configuration.')
    if not path.exists():
        return None
    if not path.is_file():
        raise ImproperlyConfigured('Public checkout test configuration must be a regular file.')
    allowed = {'SSM_PUBLIC_TEST_ACCESS_SECRET', 'STRIPE_PUBLIC_KEY', 'STRIPE_SECRET_KEY', 'STRIPE_WH_SECRET'}
    values = {}
    try:
        for line in path.read_text(encoding='utf-8-sig').splitlines():
            if not line.strip() or line.lstrip().startswith('#'):
                continue
            name, sep, value = line.partition('=')
            name, value = name.strip(), value.strip()
            if not sep or name not in allowed or name in values:
                raise ImproperlyConfigured('Invalid public checkout test configuration.')
            values[name] = value
    except (OSError, UnicodeError):
        raise ImproperlyConfigured('Cannot read public checkout test configuration.') from None
    access = values.get('SSM_PUBLIC_TEST_ACCESS_SECRET', '')
    config = _configuration(values, '.local/public-checkout-test.env')
    if (config.error or not re.fullmatch(r'[A-Za-z0-9_-]{32,128}', access)
            or not config.public_key.startswith('pk_test_')
            or not config.secret_key.startswith(('sk_test_', 'rk_test_'))
            or not config.webhook_secret.startswith('whsec_')):
        raise ImproperlyConfigured('Public checkout testing requires a complete test-only Stripe set and strong access secret.')
    return config, access


class PublicCheckoutTestGate:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not settings.PUBLIC_CHECKOUT_TEST_MODE:
            return self.get_response(request)
        # Only the signature-verified POST webhook bypasses tester authentication.
        if request.method == 'POST' and request.path_info == '/checkout/wh/':
            response = self.get_response(request)
        else:
            header = request.META.get('HTTP_AUTHORIZATION', '')
            authorized = False
            if header.startswith('Basic ') and len(header) <= 1024:
                try:
                    supplied = base64.b64decode(header[6:], validate=True)
                    expected = ('tester:' + settings.SSM_PUBLIC_TEST_ACCESS_SECRET).encode('ascii')
                    authorized = hmac.compare_digest(supplied, expected)
                except (ValueError, binascii.Error):
                    pass
            if authorized:
                response = self.get_response(request)
            else:
                response = HttpResponse('Private South Sound checkout testing. No real payments.', status=401)
                response['WWW-Authenticate'] = 'Basic realm="South Sound private checkout test", charset="UTF-8"'
        response['Cache-Control'] = 'private, no-store'
        response['X-Robots-Tag'] = 'noindex, nofollow'
        patch_vary_headers(response, ('Authorization',))
        return response


def test_context(request):
    return {'public_checkout_test_mode': settings.PUBLIC_CHECKOUT_TEST_MODE}
