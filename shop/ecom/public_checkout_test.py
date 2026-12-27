"""Explicit Stripe sandbox on the existing public shop DB."""
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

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
    # Accept legacy access-secret entries so existing credentials need no edits.
    config = _configuration(values, '.local/public-checkout-test.env')
    if (config.error
            or not config.public_key.startswith('pk_test_')
            or not config.secret_key.startswith(('sk_test_', 'rk_test_'))
            or not config.webhook_secret.startswith('whsec_')):
        raise ImproperlyConfigured('Public checkout testing requires a complete test-only Stripe set.')
    return config


class PublicCheckoutTestHeaders:
    """Keep test responses out of caches and search indexes without blocking visitors."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if settings.PUBLIC_CHECKOUT_TEST_MODE:
            response['Cache-Control'] = 'private, no-store'
            response['X-Robots-Tag'] = 'noindex, nofollow'
        return response


def test_context(request):
    return {'public_checkout_test_mode': settings.PUBLIC_CHECKOUT_TEST_MODE}
