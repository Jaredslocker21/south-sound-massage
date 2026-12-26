import json
import logging
import stripe
from django.conf import settings
from django.contrib import messages
from django.db import IntegrityError, transaction
from django.http import Http404, JsonResponse
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.crypto import constant_time_compare
from django.views.decorators.http import require_POST, require_http_methods
from .forms import OrderForm
from .models import Order, OrderLineItem
from .payment_service import CheckoutError, cart_snapshot, finalize_payment, intent_matches, minor_units, requires_shipping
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


def _payment_mode():
    """Fail closed when keys are absent, mismatched or live in development."""
    public = settings.STRIPE_PUBLIC_KEY
    secret = settings.STRIPE_SECRET_KEY
    if not settings.STRIPE_WH_SECRET.startswith('whsec_'):
        return None
    if public.startswith('pk_test_') and secret.startswith(('sk_test_', 'rk_test_')):
        return 'test' if not settings.PUBLIC_HOSTING or settings.PUBLIC_CHECKOUT_TEST_MODE else None
    if public.startswith('pk_live_') and secret.startswith(('sk_live_', 'rk_live_')):
        return 'live' if settings.PUBLIC_HOSTING and not settings.PUBLIC_CHECKOUT_TEST_MODE else None
    return None


def _stripe_intent(pid):
    mode = _payment_mode()
    if not mode:
        raise CheckoutError('Payment configuration is unavailable.')
    stripe.api_key = settings.STRIPE_SECRET_KEY
    intent = stripe.PaymentIntent.retrieve(pid)
    if intent.livemode != (mode == 'live'):
        raise CheckoutError('Payment environment mismatch.')
    return intent


def _can_view(request, order):
    if order.user_profile_id:
        return request.user.is_authenticated and order.user_profile.user_id == request.user.pk
    return order.order_number in request.session.get('checkout_orders', [])


@require_POST
def cache_checkout_data(request):
    try:
        pid = _session_intent(request)
        cart = request.session.get('cart', {})
        if request.session.get('checkout_cart') != cart:
            raise CheckoutError('Your cart changed. Reopen checkout to confirm the new items.')
        items, total, delivery, grand = cart_snapshot(cart)
        shipping = requires_shipping(items)
        form = OrderForm(request.POST, requires_shipping=shipping)
        if not form.is_valid():
            return JsonResponse({'error': 'Please check the contact and delivery details.'}, status=400)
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
                if order.is_public_test != settings.PUBLIC_CHECKOUT_TEST_MODE or not _can_view(request, order) or order.payment_status != Order.PaymentStatus.PENDING or order.original_cart != original_cart or order.grand_total != grand or order.requires_shipping != shipping:
                    raise CheckoutError('Order has changed. Reopen checkout.')
                for name in form.Meta.fields:
                    setattr(order, name, form.cleaned_data[name])
                order.save_delivery_info = bool(not settings.PUBLIC_CHECKOUT_TEST_MODE and shipping and profile and request.POST.get('save_info') == 'true')
                order.save()
            else:
                order = form.save(commit=False)
                if settings.PUBLIC_CHECKOUT_TEST_MODE:
                    order.order_number = Order.public_test_order_number()
                order.stripe_pid = pid
                order.user_profile = profile
                order.original_cart = original_cart
                order.payment_status = Order.PaymentStatus.PENDING
                order.payment_currency = currency
                order.requires_shipping = shipping
                order.save_delivery_info = bool(not settings.PUBLIC_CHECKOUT_TEST_MODE and shipping and profile and request.POST.get('save_info') == 'true')
                order.order_total, order.delivery_cost, order.grand_total = total, delivery, grand
                order.save()
                # Snapshot line totals without triggering legacy total recalculation.
                OrderLineItem.objects.bulk_create([
                    OrderLineItem(order=order, product=product, quantity=qty, lineitem_total=line_total)
                    for product, qty, line_total in items
                ])
        allowed = request.session.get('checkout_orders', [])
        request.session['checkout_orders'] = list(dict.fromkeys([*allowed, order.order_number]))[-20:]
        return JsonResponse({'order_number': order.order_number,
                             'return_url': reverse('checkout_return', args=[order.order_number])})
    except CheckoutError as exc:
        return JsonResponse({'error': str(exc)}, status=409)
    except IntegrityError:
        return JsonResponse({'error': 'Checkout is already being prepared. Please retry.'}, status=409)
    except Exception:
        logger.exception('Failed to prepare payment')
        return JsonResponse({'error': 'Payment is temporarily unavailable. Please try again.'}, status=503)


@never_cache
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
        cart = request.session.get('cart', {})
        items, _, _, grand = cart_snapshot(cart)
        shipping = requires_shipping(items)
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
    if not initial.get('country'):
        initial['country'] = 'SE'
    secret = ''
    mode = _payment_mode()
    current = request.session.get('checkout_client_secret', '')
    # If confirmation was attempted, do not create a second intent merely
    # because the buyer refreshed the checkout or returned from a redirect.
    if current and mode:
        pid = current.split('_secret', 1)[0]
        previous = Order.objects.filter(stripe_pid=pid).exclude(
            payment_status=Order.PaymentStatus.LEGACY).first()
        if previous and _can_view(request, previous):
            if previous.payment_status != Order.PaymentStatus.PENDING:
                return redirect('checkout_success', order_number=previous.order_number)
            try:
                intent = _stripe_intent(pid)
                if intent.status in ('succeeded', 'processing', 'requires_action', 'requires_capture'):
                    return redirect('checkout_return', order_number=previous.order_number)
                same_cart = request.session.get('checkout_cart') == cart
                if same_cart and previous.requires_shipping == shipping and intent_matches(intent, grand, settings.STRIPE_CURRENCY):
                    if intent.status in ('requires_payment_method', 'requires_confirmation'):
                        secret = current
                if not secret and intent.status in ('requires_payment_method', 'requires_confirmation'):
                    stripe.PaymentIntent.cancel(pid)
                elif not secret and intent.status != 'canceled':
                    return redirect('checkout_return', order_number=previous.order_number)
            except Exception:
                logger.exception('Could not verify previous checkout; review the existing order')
                return redirect('checkout_success', order_number=previous.order_number)
    if not secret:
        request.session.pop('checkout_client_secret', None)
        request.session.pop('checkout_cart', None)
        # Do not silently relabel SEK prices or use incorrect minor units.
        if mode and settings.STRIPE_CURRENCY.lower() == 'sek':
            try:
                stripe.api_key = settings.STRIPE_SECRET_KEY
                intent = stripe.PaymentIntent.create(
                    amount=minor_units(grand), currency='sek',
                    description='South Sound Massage & Supply' + (' — sandbox' if mode == 'test' else ''),
                    # Stripe determines eligible methods using Dashboard settings.
                    metadata={'source': 'south_sound_storefront', 'environment': mode})
                secret = intent.client_secret
                request.session['checkout_client_secret'] = secret
                request.session['checkout_cart'] = cart
            except Exception:
                logger.exception('Unable to initiate checkout')
    return render(request, 'checkout/checkout.html', {
        'order_form': OrderForm(initial=initial, requires_shipping=shipping),
        'stripe_public_key': settings.STRIPE_PUBLIC_KEY if mode else '',
        'client_secret': secret,
        'requires_shipping': shipping,
        'stripe_test_mode': mode == 'test',
    })


@never_cache
@require_http_methods(['GET'])
def checkout_return(request, order_number):
    """Handle Stripe redirect and card success using only our saved order ID.

    Never trust redirect_status, payment_intent or client-secret query values.
    Redirect immediately to a clean order URL.
    """
    order = get_object_or_404(Order, order_number=order_number)
    if not _can_view(request, order):
        raise Http404
    if order.payment_status == Order.PaymentStatus.PENDING:
        try:
            finalize_payment(_stripe_intent(order.stripe_pid))
        except Exception:
            logger.exception('Payment return verification deferred to webhook')
    response = redirect('checkout_success', order_number=order.order_number)
    response['Referrer-Policy'] = 'no-referrer'
    return response


@never_cache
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


@never_cache
@require_http_methods(['GET'])
def payment_confirmation(request, order_number):
    # A printable confirmation is not proof of payment until the server has
    # verified the provider's payment. Use the same ownership gate as checkout.
    order = get_object_or_404(Order.objects.prefetch_related('lineitems__product'),
                              order_number=order_number,
                              payment_status=Order.PaymentStatus.PAID)
    if not _can_view(request, order):
        raise Http404
    return render(request, 'checkout/payment_confirmation.html', {'order': order})
