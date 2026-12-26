"""Load a single Stripe credential set without executing an environment file.

Explicit process variables win as a set; never combine keys from different
sources. The production and development files are separate, Git-ignored files.
"""
from dataclasses import dataclass, field
import os
from pathlib import Path
import re


NAMES = ('STRIPE_PUBLIC_KEY', 'STRIPE_SECRET_KEY', 'STRIPE_WH_SECRET',
         'STRIPE_WEBHOOK_SECRET')


@dataclass(frozen=True)
class StripeConfiguration:
    public_key: str = field(default='', repr=False)
    secret_key: str = field(default='', repr=False)
    webhook_secret: str = field(default='', repr=False)
    source: str = 'none'
    error: str = ''


def _configuration(values, source):
    canonical = values.get('STRIPE_WH_SECRET', '')
    alias = values.get('STRIPE_WEBHOOK_SECRET', '')
    if canonical and alias and canonical != alias:
        return StripeConfiguration(source=source, error='Conflicting webhook secret names.')
    keys = (values.get('STRIPE_PUBLIC_KEY', ''), values.get('STRIPE_SECRET_KEY', ''), canonical or alias)
    if not all(keys):
        return StripeConfiguration(source=source, error='Stripe credential set is incomplete.')
    if any(not re.fullmatch(r'[A-Za-z0-9_-]+', key) for key in keys):
        return StripeConfiguration(source=source, error='Invalid Stripe credential format.')
    return StripeConfiguration(*keys, source=source)


def load_stripe_configuration(repo_root, public_hosting, environ=None):
    environ = os.environ if environ is None else environ
    values = {name: environ.get(name, '').strip() for name in NAMES}
    if any(values.values()):
        return _configuration(values, 'process environment')
    relative = Path('.local') / ('stripe-live.env' if public_hosting else 'stripe-test.env')
    path = Path(repo_root) / relative
    source = relative.as_posix()
    if path.is_symlink() or path.parent.is_symlink():
        return StripeConfiguration(source=source, error='Refusing symlinked Stripe configuration.')
    if not path.exists():
        return StripeConfiguration()
    if not path.is_file():
        return StripeConfiguration(source=source, error='Stripe configuration must be a regular file.')
    values = {}
    try:
        for number, line in enumerate(path.read_text(encoding='utf-8-sig').splitlines(), 1):
            if not line.strip() or line.lstrip().startswith('#'):
                continue
            name, sep, value = line.partition('=')
            name, value = name.strip(), value.strip()
            if not sep or name not in NAMES or name in values:
                return StripeConfiguration(source=source, error=f'Invalid Stripe configuration line {number}.')
            values[name] = value
    except (OSError, UnicodeError):
        return StripeConfiguration(source=source, error='Unable to read Stripe configuration.')
    return _configuration(values, source)
