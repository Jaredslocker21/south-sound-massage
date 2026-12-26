#!/usr/bin/env python3
"""Development-only commands. No live credentials, mail, or production DB access."""
import argparse
import getpass
import os
from pathlib import Path
import re
import secrets
import shlex
import subprocess
import sys
import tempfile

SHOP = Path(__file__).resolve().parent
DATA = SHOP.parent / '.local' / 'phase3'
MODULE = 'ecom.phase3_settings'
DJANGO_SECRET = 'SSM_PHASE3_DJANGO_SECRET'
KEYS = (
    ('SSM_PHASE3_STRIPE_PUBLIC_KEY', 'Stripe test publishable key', ('pk_test_',)),
    ('SSM_PHASE3_STRIPE_SECRET_KEY', 'Stripe test secret key', ('sk_test_', 'rk_test_')),
    ('SSM_PHASE3_STRIPE_WEBHOOK_SECRET', 'Stripe CLI webhook signing secret', ('whsec_',)),
)
ALLOWED = {key for key, _, _ in KEYS} | {DJANGO_SECRET}


def run_manage(env, *args):
    subprocess.run([sys.executable, 'manage.py', *args, f'--settings={MODULE}'], cwd=SHOP, env=env, check=True)


def safe_data_directory():
    if DATA.parent.is_symlink() or DATA.is_symlink() or (DATA / 'sandbox.sqlite3').is_symlink():
        raise SystemExit('STOP: Refusing a symlinked sandbox path.')
    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)


def private_file():
    path = DATA / '.env'
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise SystemExit('STOP: Refusing a non-regular private configuration file.')
    return path


def read_private_config():
    """Read only the named sandbox values. Never execute the file as shell code."""
    path = private_file()
    if not path.exists():
        return {}
    result = {}
    try:
        lines = path.read_text(encoding='utf-8').splitlines()
    except (OSError, UnicodeError):
        raise SystemExit('STOP: Unable to read the private configuration.') from None
    for number, line in enumerate(lines, 1):
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        key, separator, raw = line.partition('=')
        key = key.strip()
        if not separator or key not in ALLOWED or key in result:
            raise SystemExit(f'STOP: Unknown or duplicate configuration name on line {number}.')
        try:
            parts = shlex.split(raw, comments=False, posix=True)
        except ValueError:
            raise SystemExit(f'STOP: Invalid private configuration on line {number}.') from None
        if len(parts) != 1 or not re.fullmatch(r'[A-Za-z0-9_-]+', parts[0]):
            raise SystemExit(f'STOP: Invalid private configuration value on line {number}.')
        result[key] = parts[0]
    return result


def prompt_key(env, key, label, prefixes):
    value = env.get(key) or getpass.getpass(label + ': ').strip()
    if not value.startswith(prefixes) or not re.fullmatch(r'[A-Za-z0-9_-]+', value):
        raise SystemExit('STOP: Incorrect key type or format; Phase 3 accepts test keys only.')
    env[key] = value


def store_private_config(values):
    path = private_file()
    # It must be ignored AND untracked. Do not write credentials if Git cannot verify that.
    checked = subprocess.run(['git', 'check-ignore', '-q', '--', str(path.relative_to(SHOP.parent))],
                             cwd=SHOP.parent, capture_output=True)
    if checked.returncode != 0:
        raise SystemExit('STOP: Private configuration is not Git-ignored or is already tracked.')
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=DATA, delete=False) as handle:
            temp = Path(handle.name)
            handle.write('# Local Stripe sandbox only. Never copy to production or share.\n')
            for key, _, _ in KEYS:
                handle.write(f'{key}={values[key]}\n')
            handle.write(f'{DJANGO_SECRET}={values[DJANGO_SECRET]}\n')
        os.chmod(temp, 0o600)
        os.replace(temp, path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
    if os.name == 'posix' and path.stat().st_mode & 0o077:
        print('WARNING: Filesystem permissions are not private; keep this directory on a protected local disk.')
    print('Private sandbox configuration saved. No values printed.')


def configure(replace=False):
    values = {} if replace else read_private_config()
    for key, label, prefixes in KEYS:
        prompt_key(values, key, label, prefixes)
    # Preserve the session signing key even when rotating Stripe credentials.
    # Replacing a malformed file intentionally generates a new session key.
    if DJANGO_SECRET not in values and replace:
        try:
            previous = read_private_config()
        except SystemExit:
            previous = {}
        if DJANGO_SECRET in previous:
            values[DJANGO_SECRET] = previous[DJANGO_SECRET]
    values.setdefault(DJANGO_SECRET, secrets.token_urlsafe(48))
    store_private_config(values)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('init', 'admin', 'configure', 'run', 'check'))
    parser.add_argument('--replace', action='store_true', help='Replace saved test credentials (configure only)')
    args = parser.parse_args()
    if args.replace and args.action != 'configure':
        parser.error('--replace is only for configure')
    safe_data_directory()
    if args.action == 'configure':
        configure(args.replace)
        return
    env = os.environ.copy()
    env['PUBLIC_HOSTING'] = 'False'
    if args.action == 'run':
        # Explicit environment variables take precedence, as with standard dotenv loaders.
        for key, value in read_private_config().items():
            env.setdefault(key, value)
    else:
        # Maintenance commands need no payment credentials.
        for key, _, _ in KEYS:
            env.pop(key, None)
    env.setdefault(DJANGO_SECRET, secrets.token_urlsafe(48))
    if args.action == 'init':
        run_manage(env, 'migrate', '--noinput')
        run_manage(env, 'shell', '-c', "from products.models import Product, Category; c,_=Category.objects.get_or_create(name='massage',defaults={'friendly_name':'Massage'}); p,created=Product.objects.get_or_create(sku='PHASE3-DEMO-MASSAGE',defaults={'name':'60-minute massage — sandbox example','category':c,'price':'200.00','inventory':10,'fulfillment_type':'service','description':'Demonstration service. Appointment arranged separately after payment. Test only.','alt_tag':'60-minute massage'}); print('Demo product created' if created else 'Demo product already exists')")
        print(f'Isolated sandbox database: {DATA / "sandbox.sqlite3"}')
    elif args.action == 'admin':
        run_manage(env, 'createsuperuser')
    elif args.action == 'check':
        run_manage(env, 'check')
        print('Sandbox database only. Email is console-only. No API calls made.')
    else:
        if not (DATA / 'sandbox.sqlite3').is_file():
            raise SystemExit('Run python phase3.py init first.')
        for key, label, prefixes in KEYS:
            prompt_key(env, key, label, prefixes)
        run_manage(env, 'migrate', '--check')
        print('TEST MODE ONLY · http://localhost:8002 · email printed locally · no live money')
        run_manage(env, 'runserver', '0.0.0.0:8002', '--noreload')


if __name__ == '__main__':
    main()
