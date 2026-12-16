import json
import logging
import stripe
from django.conf import settings
from django.contrib import messages
from django.db import IntegrityError, transaction
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.crypto import constant_time_compare
from django.views.decorators.http import require_POST, require_http_methods
from .forms import OrderForm
from .models import Order, OrderLineItem
from .payment_service import CheckoutError, cart_snapshot, finalize_payment, intent_matches, minor_units
from profiles.models import UserProfile

logger = logging.getLogger(__name__)


def _profile(request):
    return UserProfile.objects.filter(user=request.user).first() if request.user.is_authenticated else None


def _session_intent(request):
    secret = request.POST.get('client_secret', '')
    current = request.session.get('checkout_client_secret', '')
    if not secret or not current or not constant_time_compare(secret, current):
        raise CheckoutError('This checkout session is no longer valid. Reopen checkout.')
    return secret.split('_secret', 1)[0]


def _stripe_intent(pid):
    stripe.api_key = settings.STRIPE_SECRET_KEY
    return stripe.PaymentIntent.retrieve(pid)


def _can_view(request, order):
    if order.user_profile_id:
        return request.user.is_authenticated and order.user_profile.user_id == request.user.pk
    return order.order_number in request.session.get('checkout_orders', [])


@require_POST
def cache_checkout_data(request):
    form = OrderForm(request.POST)
    if not form.is_valid():
        return JsonResponse({'error': 'Please check the delivery and contact details.'}, status=400)
    try:
        pid = _session_intent(request)
        cart = request.session.get('cart', {})
        if request.session.get('checkout_cart') != cart:
            raise CheckoutError('Your cart changed. Reopen checkout to confirm the new items.')
        items, total, delivery, grand = cart_snapshot(cart)
        currency = settings.STRIPE_CURRENCY.lower()
        intent = _stripe_intent(pid)
        if not intent_matches(intent, grand, currency) or intent.status not in (
            'requires_payment_method', 'requires_confirmation', 'requires_action'
        ):
            raise CheckoutError('Your checkout amount or payment status has changed. Reopen checkout.')
        profile = _profile(request)
        with transaction.atomic():
            # Never operate on a historical Stripe order using the new flow.
            if Order.objects.filter(stripe_pid=pid, payment_status=Order.PaymentStatus.LEGACY).exists():
                raise CheckoutError('Reopen checkout to create a new payment.')
            order = Order.objects.select_for_update().filter(stripe_pid=pid).first()
            original_cart = json.dumps(cart, sort_keys=True)
            if order:
                if not _can_view(request, order) or order.payment_status != Order.PaymentStatus.PENDING or order.original_cart != original_cart or order.grand_total != grand:
                    raise CheckoutError('Order has changed. Reopen checkout.')
                for name in form.Meta.fields:
                    setattr(order, name, form.cleaned_data[name])
                order.save_delivery_info = bool(profile and request.POST.get('save_info') == 'true')
                order.save()
            else:
                order = form.save(commit=False)
                order.stripe_pid = pid
                order.user_profile = profile
                order.original_cart = original_cart
                order.payment_status = Order.PaymentStatus.PENDING
                order.payment_currency = currency
                order.save_delivery_info = bool(profile and request.POST.get('save_info') == 'true')
                order.order_total, order.delivery_cost, order.grand_total = total, delivery, grand
                order.save()
                # Snapshot line totals without triggering legacy total recalculation.
                OrderLineItem.objects.bulk_create([
                    OrderLineItem(order=order, product=product, quantity=qty, lineitem_total=line_total)
                    for product, qty, line_total in items
                ])
        allowed = request.session.get('checkout_orders', [])
        request.session['checkout_orders'] = list(dict.fromkeys([*allowed, order.order_number]))[-20:]
        return JsonResponse({'order_number': order.order_number})
    except CheckoutError as exc:
        return JsonResponse({'error': str(exc)}, status=409)
    except IntegrityError:
        return JsonResponse({'error': 'Checkout is already being prepared. Please retry.'}, status=409)
    except Exception:
        logger.exception('Failed to prepare payment')
        return JsonResponse({'error': 'Payment is temporarily unavailable. Please try again.'}, status=503)


@require_http_methods(['GET', 'POST'])
def checkout(request):
    if request.method == 'POST':
        try:
            pid = _session_intent(request)
            order = get_object_or_404(Order, stripe_pid=pid, payment_status__in=[
                Order.PaymentStatus.PENDING, Order.PaymentStatus.PAID, Order.PaymentStatus.REVIEW])
            if not _can_view(request, order):
                raise Http404
            if order.payment_status == Order.PaymentStatus.PENDING:
                try:
                    finalize_payment(_stripe_intent(pid))
                except Exception:
                    logger.exception('Payment verification deferred to webhook for order %s', order.order_number)
            return redirect('checkout_success', order_number=order.order_number)
        except CheckoutError as exc:
            messages.error(request, str(exc))
            return redirect('view_cart')
    try:
        _, _, _, grand = cart_snapshot(request.session.get('cart', {}))
    except CheckoutError as exc:
        messages.error(request, str(exc))
        return redirect('view_cart')
    profile = _profile(request)
    initial = {}
    if profile:
        initial = {'full_name': request.user.get_full_name(), 'email': request.user.email,
                   'phone_number': profile.default_phone_number, 'country': profile.default_country,
                   'postcode': profile.default_postcode, 'town_or_city': profile.default_town_or_city,
                   'street_address1': profile.default_street_address1,
                   'street_address2': profile.default_street_address2}
    secret = ''
    request.session.pop('checkout_client_secret', None)
    request.session.pop('checkout_cart', None)
    # Local/offline previews do not create payment intents without credentials.
    if settings.STRIPE_PUBLIC_KEY and settings.STRIPE_SECRET_KEY and settings.STRIPE_WH_SECRET:
        try:
            stripe.api_key = settings.STRIPE_SECRET_KEY
            intent = stripe.PaymentIntent.create(
                amount=minor_units(grand), currency=settings.STRIPE_CURRENCY,
                payment_method_types=['card'])
            secret = intent.client_secret
            request.session['checkout_client_secret'] = secret
            request.session['checkout_cart'] = request.session.get('cart', {})
        except Exception:
            logger.exception('Unable to initiate checkout')
    return render(request, 'checkout/checkout.html', {
        'order_form': OrderForm(initial=initial), 'stripe_public_key': settings.STRIPE_PUBLIC_KEY,
        'client_secret': secret,
    })


def checkout_success(request, order_number):
    order = get_object_or_404(Order, order_number=order_number)
    if not _can_view(request, order):
        raise Http404
    current_secret = request.session.get('checkout_client_secret', '')
    if order.payment_status == Order.PaymentStatus.PAID and current_secret.split('_secret', 1)[0] == order.stripe_pid:
        try:
            # Do not erase a different cart that was started in another tab.
            if json.loads(order.original_cart) == request.session.get('cart'):
                request.session.pop('cart', None)
        except (ValueError, TypeError):
            pass
        request.session.pop('checkout_client_secret', None)
        request.session.pop('checkout_cart', None)
    return render(request, 'checkout/checkout_success.html', {'order': order})
