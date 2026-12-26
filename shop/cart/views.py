from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from products.models import Product
from ecom.redirects import is_shop_path


def view_cart(request):
    return render(request, 'cart/cart.html')


def _quantity(request):
    try:
        quantity = int(request.POST.get('quantity', ''))
    except (ValueError, TypeError):
        return None
    return quantity if 0 <= quantity <= 99 else None


def _destination(request, product):
    url = request.POST.get('redirect_url', '')
    # Stay inside the shop mount, even on the shared production domain.
    if is_shop_path(url) and url_has_allowed_host_and_scheme(
        url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return url
    return redirect('product_detail', product_id=product.pk).url


@require_POST
def add_to_cart(request, item_id):
    product = get_object_or_404(Product, pk=item_id)
    cart = request.session.get('cart', {})
    count = _quantity(request)
    current = cart.get(str(product.pk), 0)
    if type(current) is not int or current < 0:
        current = 0
    if not count or current + count > min(product.inventory, 99):
        messages.error(request, 'Please choose an available quantity (up to 99 per product).')
    else:
        cart[str(product.pk)] = current + count
        request.session['cart'] = cart
        messages.success(request, 'Cart updated.')
    return redirect(_destination(request, product))


@require_POST
def adjust_cart(request, item_id):
    product = get_object_or_404(Product, pk=item_id)
    cart = request.session.get('cart', {})
    count = _quantity(request)
    if count is None or count > product.inventory:
        messages.error(request, 'Please choose an available quantity.')
    elif count == 0:
        cart.pop(str(product.pk), None)
        messages.success(request, 'Item removed.')
    elif str(product.pk) in cart:
        cart[str(product.pk)] = count
        messages.success(request, 'Cart updated.')
    request.session['cart'] = cart
    return redirect('view_cart')


@require_POST
def remove_from_cart(request, item_id):
    cart = request.session.get('cart', {})
    cart.pop(str(item_id), None)
    request.session['cart'] = cart
    messages.success(request, 'Item removed.')
    return HttpResponse(status=200)
