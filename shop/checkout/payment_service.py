"""Server-owned checkout snapshot and idempotent fulfillment."""
import logging
from decimal import Decimal
from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import F
from django.template.loader import render_to_string
from cart.contexts import delivery_for
from products.models import Product
from .models import Order

logger = logging.getLogger(__name__)


class CheckoutError(Exception):
    pass


def cart_snapshot(cart):
    if not isinstance(cart, dict) or not cart:
        raise CheckoutError('Your cart is empty.')
    items = []
    for key, quantity in cart.items():
        try:
            pk = int(key)
        except (ValueError, TypeError, OverflowError):
            raise CheckoutError('Your cart contains an invalid product.')
        if str(pk) != str(key) or pk <= 0 or type(quantity) is not int or not 1 <= quantity <= 99:
            raise CheckoutError('Your cart contains an invalid quantity.')
        try:
            product = Product.objects.get(pk=pk)
        except (Product.DoesNotExist, OverflowError):
            raise CheckoutError('A product is no longer available.')
        if product.inventory < quantity or product.price <= 0:
            raise CheckoutError('A product is unavailable in the requested quantity. Please update your cart.')
        items.append((product, quantity, product.price * quantity))
    total = sum((line[2] for line in items), Decimal('0.00'))
    delivery = delivery_for(total)
    grand_total = total + delivery
    # Match the existing DecimalField limits and Stripe's positive amount requirements.
    if any(line[2] > Decimal('9999.99') for line in items) or delivery > Decimal('9999.99') or grand_total > Decimal('99999999.99'):
        raise CheckoutError('Your cart exceeds the maximum order value. Please contact the shop.')
    return items, total, delivery, grand_total


def minor_units(amount):
    return int(amount * 100)


def intent_matches(intent, amount, currency):
    return intent.amount == minor_units(amount) and intent.currency.lower() == currency.lower()


def send_confirmation(order_id):
    try:
        order = Order.objects.get(pk=order_id)
        subject = render_to_string('checkout/confirmation_emails/confirmation_email_subject.txt', {'order': order})
        body = render_to_string('checkout/confirmation_emails/confirmation_email_body.txt',
                                {'order': order, 'contact_email': settings.DEFAULT_FROM_EMAIL})
        send_mail(' '.join(subject.splitlines()), body, settings.DEFAULT_FROM_EMAIL, [order.email])
    except Exception:
        logger.exception('Confirmation email needs manual retry for order %s', order_id)


def _review(order, reason):
    order.payment_status = Order.PaymentStatus.REVIEW
    order.payment_review_reason = reason
    order.save(update_fields=['payment_status', 'payment_review_reason'])
    logger.error('Payment needs manual review: order=%s reason=%s', order.order_number, reason)
    return order


class StockConflict(Exception):
    pass


@transaction.atomic
def finalize_payment(intent):
    # Ignore historical orders rather than deducting inventory from them again.
    order = Order.objects.select_for_update().filter(
        stripe_pid=intent.id
    ).exclude(payment_status=Order.PaymentStatus.LEGACY).first()
    if order is None:
        if Order.objects.filter(stripe_pid=intent.id, payment_status=Order.PaymentStatus.LEGACY).exists():
            logger.warning('Historical payment event requires existing order reconciliation: %s', intent.id)
            return None
        raise CheckoutError('Payment has no prepared order. Reconcile manually in Stripe.')
    if order.payment_status != Order.PaymentStatus.PENDING:
        return order
    if intent.status != 'succeeded':
        return order
    if not intent_matches(intent, order.grand_total, order.payment_currency) or intent.amount_received != minor_units(order.grand_total):
        return _review(order, 'Stripe amount or currency does not match the order.')
    # The conditional state transition claims this order once. It also obtains
    # SQLite's write lock; the transaction rolls back on any unexpected failure.
    claimed = Order.objects.filter(pk=order.pk, payment_status=Order.PaymentStatus.PENDING).update(
        payment_status=Order.PaymentStatus.PAID)
    if not claimed:
        order.refresh_from_db()
        return order
    try:
        with transaction.atomic():
            lines = list(order.lineitems.order_by('product_id'))
            if not lines:
                raise StockConflict()
            for line in lines:
                if line.quantity <= 0 or not Product.objects.filter(
                    pk=line.product_id, inventory__gte=line.quantity
                ).update(inventory=F('inventory') - line.quantity):
                    raise StockConflict()
    except StockConflict:
        return _review(order, 'Paid but inventory unavailable; contact customer and arrange fulfillment or refund.')
    order.payment_status = Order.PaymentStatus.PAID
    if order.save_delivery_info and order.user_profile_id:
        profile = order.user_profile
        profile.default_phone_number = order.phone_number
        profile.default_country = order.country
        profile.default_postcode = order.postcode
        profile.default_town_or_city = order.town_or_city
        profile.default_street_address1 = order.street_address1
        profile.default_street_address2 = order.street_address2
        profile.save()
    transaction.on_commit(lambda: send_confirmation(order.pk), robust=True)
    return order
