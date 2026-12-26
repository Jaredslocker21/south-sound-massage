"""Validate shop-local return paths at both the account and cart boundaries."""
from urllib.parse import unquote, urlsplit

from django.conf import settings
from django.urls import get_script_prefix


def is_shop_path(url):
    # The application generates root-relative URL names. Never accept an
    # external URL (including the public massage site) as a return target.
    if not url or not url.startswith('/') or url.startswith('//'):
        return False
    try:
        target = urlsplit(url)
    except ValueError:
        return False
    if target.scheme or target.netloc or not target.path.startswith('/'):
        return False
    path = target.path
    # Reject browser-normalized traversal or backslashes, including encoded
    # forms, rather than rewriting the supplied return target.
    for _ in range(4):
        decoded = unquote(path)
        if decoded == path:
            break
        path = decoded
    else:
        return False
    if ('\\' in path or path.startswith('//') or any(ord(char) < 32 or ord(char) == 127 for char in path) or
            any(part in ('.', '..') for part in path.split('/'))):
        return False
    prefix = (settings.FORCE_SCRIPT_NAME or get_script_prefix()).rstrip('/')
    if not prefix:
        return True
    return target.path.startswith(prefix + '/') and path.startswith(prefix + '/')
