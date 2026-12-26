"""Keep account-flow redirects within the Django storefront."""
from allauth.account.adapter import DefaultAccountAdapter

from .redirects import is_shop_path


class ShopAccountAdapter(DefaultAccountAdapter):
    def is_safe_url(self, url):
        return bool(url and super().is_safe_url(url) and is_shop_path(url))
