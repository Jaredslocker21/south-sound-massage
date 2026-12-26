from pathlib import Path
import os
import dj_database_url


# ==================================================
# ENVIRONMENT
# ==================================================

BASE_DIR = Path(__file__).resolve().parent.parent

if (BASE_DIR / "env.py").exists():
    import env


# ==================================================
# SECURITY
# ==================================================

SECRET_KEY = os.environ['SECRET_KEY']

DEBUG = os.getenv('DJANGO_DEBUG', 'False').lower() == 'true'

ALLOWED_HOSTS = [
    'localhost',
    '127.0.0.1',
    'southsoundmassage.se',
    'www.southsoundmassage.se',
]

ALLOWED_HOSTS += [
    host.strip()
    for host in os.getenv('DJANGO_ALLOWED_HOSTS', '').split(',')
    if host.strip()
]

CSRF_TRUSTED_ORIGINS = [
    'https://southsoundmassage.se',
    'https://www.southsoundmassage.se',
]

CSRF_TRUSTED_ORIGINS += [
    origin.strip()
    for origin in os.getenv('DJANGO_TRUSTED_ORIGINS', '').split(',')
    if origin.strip()
]


# ==================================================
# APPLICATIONS
# ==================================================

INSTALLED_APPS = [

    # Django
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.sites',

    # Authentication
    'allauth',
    'allauth.account',
    'allauth.socialaccount',

    # South Sound Massage Supply
    'home',
    'products',
    'cart',
    'checkout',
    'profiles',
    'reviews',
    'contact',
    'offers',
    'community',
    'marketing',

    # Third-party applications
    'crispy_forms',
    'crispy_bootstrap4',
    'storages',
    'django_summernote',
]


# ==================================================
# MIDDLEWARE
# ==================================================

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'ecom.middleware.PublicLandingMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'allauth.account.middleware.AccountMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]


# ==================================================
# URL CONFIGURATION
# ==================================================

ROOT_URLCONF = 'ecom.urls'

WSGI_APPLICATION = 'ecom.wsgi.application'


# ==================================================
# TEMPLATES
# ==================================================

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',

        'DIRS': [
            BASE_DIR / 'templates',
            BASE_DIR / 'templates' / 'allauth',
        ],

        'APP_DIRS': True,

        'OPTIONS': {

            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'django.template.context_processors.media',
                'cart.contexts.cart_contents',
            ],

            'builtins': [
                'crispy_forms.templatetags.crispy_forms_tags',
                'crispy_forms.templatetags.crispy_forms_field',
            ],
        },
    },
]


# ==================================================
# DATABASE
# ==================================================

if os.getenv('DATABASE_URL'):

    DATABASES = {
        'default': dj_database_url.parse(
            os.environ['DATABASE_URL']
        )
    }

else:

    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }


# ==================================================
# AUTHENTICATION
# ==================================================

AUTHENTICATION_BACKENDS = [

    'django.contrib.auth.backends.ModelBackend',

    'allauth.account.auth_backends.AuthenticationBackend',
]

SITE_ID = 1

ACCOUNT_LOGIN_METHODS = {
    'username',
    'email',
}

ACCOUNT_SIGNUP_FIELDS = [
    'email*',
    'username*',
    'password1*',
    'password2*',
]

ACCOUNT_EMAIL_VERIFICATION = 'mandatory'

ACCOUNT_USERNAME_MIN_LENGTH = 4
ACCOUNT_SIGNUP_FORM_CLASS = 'profiles.signup.CustomerSignupNames'

# Use URL names so Django keeps the /shop mount prefix in production.
LOGIN_URL = 'account_login'
LOGIN_REDIRECT_URL = 'profile'
LOGOUT_REDIRECT_URL = 'home'
ACCOUNT_LOGOUT_REDIRECT_URL = 'home'
ACCOUNT_SIGNUP_REDIRECT_URL = 'profile'
ACCOUNT_ADAPTER = 'ecom.account_adapter.ShopAccountAdapter'


# ==================================================
# PASSWORD VALIDATION
# ==================================================

AUTH_PASSWORD_VALIDATORS = [

    {
        'NAME':
        'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },

    {
        'NAME':
        'django.contrib.auth.password_validation.MinimumLengthValidator',
    },

    {
        'NAME':
        'django.contrib.auth.password_validation.CommonPasswordValidator',
    },

    {
        'NAME':
        'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# ==================================================
# INTERNATIONALISATION
# ==================================================

LANGUAGE_CODE = 'en-us'

TIME_ZONE = 'Europe/Stockholm'

USE_I18N = True

USE_TZ = True


# ==================================================
# STATIC FILES
# ==================================================

STATIC_URL = '/static/'

STATICFILES_DIRS = [
    BASE_DIR / 'static',
]

STATIC_ROOT = BASE_DIR / 'staticfiles'


# ==================================================
# MEDIA FILES
# ==================================================

MEDIA_URL = '/media/'

MEDIA_ROOT = BASE_DIR / 'media'


# ==================================================
# STORAGE
# ==================================================

STORAGES = {

    'default': {
        'BACKEND':
        'django.core.files.storage.FileSystemStorage',
    },

    'staticfiles': {
        'BACKEND':
        'whitenoise.storage.CompressedStaticFilesStorage',
    },
}


# ==================================================
# DATABASE MODEL DEFAULTS
# ==================================================

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'


# ==================================================
# CRISPY FORMS / BOOTSTRAP
# ==================================================

CRISPY_ALLOWED_TEMPLATE_PACKS = 'bootstrap4'

CRISPY_TEMPLATE_PACK = 'bootstrap4'


# ==================================================
# MESSAGES AND NOTIFICATIONS
# ==================================================

MESSAGE_STORAGE = (
    'django.contrib.messages.storage.session.SessionStorage'
)


# ==================================================
# DELIVERY
# ==================================================

FREE_DELIVERY_THRESHOLD = 50

STANDARD_DELIVERY_PERCENTAGE = 10


# ==================================================
# STRIPE
# ==================================================

STRIPE_CURRENCY = 'sek'

from .stripe_configuration import load_stripe_configuration
from .public_checkout_test import load_public_checkout_test

_public_hosting = os.getenv('PUBLIC_HOSTING', 'False').lower() == 'true'
_public_test = load_public_checkout_test(BASE_DIR.parent, _public_hosting)
PUBLIC_CHECKOUT_TEST_MODE = _public_test is not None
SSM_PUBLIC_TEST_ACCESS_SECRET = _public_test[1] if _public_test else ''
_stripe_configuration = _public_test[0] if _public_test else load_stripe_configuration(
    BASE_DIR.parent, public_hosting=_public_hosting
)
STRIPE_PUBLIC_KEY = _stripe_configuration.public_key
STRIPE_SECRET_KEY = _stripe_configuration.secret_key
STRIPE_WH_SECRET = _stripe_configuration.webhook_secret
STRIPE_CONFIG_SOURCE = _stripe_configuration.source
STRIPE_CONFIG_ERROR = _stripe_configuration.error


# ==================================================
# EMAIL — GMAIL SMTP
# ==================================================

EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'

EMAIL_USE_TLS = True

EMAIL_PORT = 587

EMAIL_HOST = 'smtp.gmail.com'

EMAIL_HOST_USER = os.getenv('EMAIL_HOST_USER')

EMAIL_HOST_PASSWORD = os.getenv('EMAIL_HOST_PASS')

DEFAULT_FROM_EMAIL = EMAIL_HOST_USER

EMAIL_TIMEOUT = 30


# ==================================================
# PRODUCTION SECURITY
# ==================================================

PUBLIC_HOSTING = (
    os.getenv('PUBLIC_HOSTING', 'False').lower() == 'true'
)

SECURE_SSL_REDIRECT = PUBLIC_HOSTING

SESSION_COOKIE_SECURE = PUBLIC_HOSTING

CSRF_COOKIE_SECURE = PUBLIC_HOSTING

SESSION_COOKIE_HTTPONLY = True

SECURE_CONTENT_TYPE_NOSNIFF = True

SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'

X_FRAME_OPTIONS = 'DENY'

if PUBLIC_HOSTING:

    DEBUG = False

    # Enable only behind our trusted HTTPS reverse proxy.
    SECURE_PROXY_SSL_HEADER = (
        'HTTP_X_FORWARDED_PROTO',
        'https',
    )
    
    # Public shop URL configuration
if PUBLIC_HOSTING:
    FORCE_SCRIPT_NAME = '/shop'
    STATIC_URL = '/shop/static/'
    MEDIA_URL = '/shop/media/'

    SESSION_COOKIE_PATH = '/shop/'
    CSRF_COOKIE_PATH = '/shop/'

# Explicit temporary public Stripe sandbox. Keep DATABASES and MEDIA_ROOT unchanged.
if PUBLIC_CHECKOUT_TEST_MODE:
    MIDDLEWARE.insert(1, 'ecom.public_checkout_test.PublicCheckoutTestGate')
    TEMPLATES[0]['OPTIONS']['context_processors'].append(
        'ecom.public_checkout_test.test_context')
    SESSION_COOKIE_NAME = 'ssm_public_test_session'
    CSRF_COOKIE_NAME = 'ssm_public_test_csrf'
    # Never email customers during a public sandbox session. Inspect test emails locally.
    EMAIL_BACKEND = 'django.core.mail.backends.filebased.EmailBackend'
    EMAIL_FILE_PATH = BASE_DIR.parent / '.local' / 'public-test-mail'
    if EMAIL_FILE_PATH.is_symlink():
        from django.core.exceptions import ImproperlyConfigured
        raise ImproperlyConfigured('Refusing symlinked test email directory.')
    DEFAULT_FROM_EMAIL = 'sandbox@example.invalid'
