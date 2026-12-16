from decimal import Decimal, ROUND_HALF_UP
from django.conf import settings
from products.models import Product


MONEY = Decimal('0.01')


def delivery_for(total):
    return (total * Decimal(str(settings.STANDARD_DELIVERY_PERCENTAGE)) / 100).quantize(
        MONEY, rounding=ROUND_HALF_UP
    ) if total < Decimal(str(settings.FREE_DELIVERY_THRESHOLD)) else Decimal('0.00')


def cart_contents(request):
    cart_items, total, product_count = [], Decimal('0.00'), 0
    cart = request.session.get('cart', {})
    for item_id, count in cart.items():
        if type(count) is not int or not 1 <= count <= 99:
            continue
        try:
            product = Product.objects.filter(pk=int(item_id)).first()
        except (ValueError, TypeError, OverflowError):
            continue
        if product is None or product.price < 0:
            continue
        total += count * product.price
        product_count += count
        cart_items.append({'item_id': item_id, 'quantity': count, 'product': product,
                           'inventory': product.inventory})
    delivery = delivery_for(total)
    threshold = Decimal(str(settings.FREE_DELIVERY_THRESHOLD))
    return {'cart_items': cart_items, 'total': total, 'product_count': product_count,
            'delivery': delivery, 'free_delivery_delta': max(threshold - total, Decimal('0.00')),
            'free_delivery_threshold': threshold, 'grand_total': total + delivery}
