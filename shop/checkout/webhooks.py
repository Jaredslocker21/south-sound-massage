from django.conf import settings
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from checkout.webhook_handler import StripeWH_Handler
from checkout.views import _payment_mode
from checkout.payment_service import stripe_value
import stripe


@require_POST
@csrf_exempt
def webhook(request):
    if not settings.STRIPE_WH_SECRET:
        return HttpResponse(status=503)
    try:
        event = stripe.Webhook.construct_event(
            request.body, request.META.get('HTTP_STRIPE_SIGNATURE', ''), settings.STRIPE_WH_SECRET)
    except Exception:
        return HttpResponse(status=400)
    mode = _payment_mode()
    if not mode or stripe_value(event, 'livemode') is not (mode == 'live'):
        return HttpResponse(status=400)
    handler = StripeWH_Handler(request)
    return {
        'payment_intent.succeeded': handler.handle_payment_intent_succeeded,
        'payment_intent.payment_failed': handler.handle_payment_intent_payment_failed,
        'charge.refunded': handler.handle_refund,
        'refund.created': handler.handle_refund,
        'refund.updated': handler.handle_refund,
        'refund.failed': handler.handle_refund,
    }.get(event['type'], handler.handle_event)(event)
