"""Local-only Stripe sandbox; never use this module in production.

The main settings are reused for apps/templates, but all data, mail, payment
credentials, host configuration, and the Django signing key are isolated.
"""
import os
import secrets
from pathlib import Path
from django.core.exceptions import ImproperlyConfigured

# Prevent a production DATABASE_URL or public proxy configuration being used.
os.environ['DATABASE_URL'] = 'sqlite:///:memory:'
os.environ['PUBLIC_HOSTING'] = 'False'
os.environ.setdefault('SECRET_KEY', secrets.token_urlsafe(48))
from .settings import *  # noqa: E402,F403

PHASE3_SANDBOX = True
PUBLIC_HOSTING = False
DEBUG = True
ALLOWED_HOSTS = ['localhost', '127.0.0.1', '[::1]']
CSRF_TRUSTED_ORIGINS = []
SECRET_KEY = os.environ.get('SSM_PHASE3_DJANGO_SECRET') or secrets.token_urlsafe(48)
SECURE_SSL_REDIRECT = False
SECURE_PROXY_SSL_HEADER = None
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
SESSION_COOKIE_PATH = '/'
CSRF_COOKIE_PATH = '/'
SESSION_COOKIE_NAME = 'ssm_phase3_session'
CSRF_COOKIE_NAME = 'ssm_phase3_csrf'
FORCE_SCRIPT_NAME = None
STATIC_URL = '/static/'
MEDIA_URL = '/media/'
PHASE3_DATA = Path(BASE_DIR).parent / '.local' / 'phase3'
DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': PHASE3_DATA / 'sandbox.sqlite3'}}
MEDIA_ROOT = PHASE3_DATA / 'media'
STATIC_ROOT = PHASE3_DATA / 'staticfiles'
EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
DEFAULT_FROM_EMAIL = 'sandbox@example.invalid'
EMAIL_HOST_USER = None
EMAIL_HOST_PASSWORD = None
STRIPE_CURRENCY = 'sek'
STRIPE_PUBLIC_KEY = os.getenv('SSM_PHASE3_STRIPE_PUBLIC_KEY', '')
STRIPE_SECRET_KEY = os.getenv('SSM_PHASE3_STRIPE_SECRET_KEY', '')
STRIPE_WH_SECRET = os.getenv('SSM_PHASE3_STRIPE_WEBHOOK_SECRET', '')
if STRIPE_PUBLIC_KEY and not STRIPE_PUBLIC_KEY.startswith('pk_test_'):
    raise ImproperlyConfigured('Phase 3 accepts only a Stripe test publishable key.')
if STRIPE_SECRET_KEY and not STRIPE_SECRET_KEY.startswith(('sk_test_', 'rk_test_')):
    raise ImproperlyConfigured('Phase 3 accepts only a Stripe test secret/restricted key.')
if STRIPE_WH_SECRET and not STRIPE_WH_SECRET.startswith('whsec_'):
    raise ImproperlyConfigured('Phase 3 requires a Stripe webhook signing secret.')
