import logging
import stripe
from django.conf import settings
from django.utils import timezone
from django.http import HttpResponse
from .payment_service import CheckoutError, finalize_payment, record_refund, refund_order, stripe_value

logger = logging.getLogger(__name__)


class StripeWH_Handler:
    def __init__(self, request):
        self.request = request

    def handle_event(self, event):
        return HttpResponse(status=200)

    def handle_payment_intent_succeeded(self, event):
        try:
            finalize_payment(event.data.object)
            return HttpResponse(status=200)
        except CheckoutError:
            logger.exception('Payment needs reconciliation: %s', event.data.object.id)
            return HttpResponse(status=503)
        except Exception:
            logger.exception('Payment finalization failed; Stripe should retry')
            return HttpResponse(status=503)

    def handle_payment_intent_payment_failed(self, event):
        # A failed card may be retried on the same payment intent; no inventory
        # has been deducted. Keep the order pending.
        return HttpResponse(status=200)

    def handle_refund(self, event):
        try:
            pid = stripe_value(event.data.object, 'payment_intent')
            if not isinstance(pid, str) or not refund_order(pid):
                return HttpResponse(status=200)
            stripe.api_key = settings.STRIPE_SECRET_KEY
            observed_at = timezone.now()
            refunds = list(stripe.Refund.list(payment_intent=pid, limit=100).auto_paging_iter())
            record_refund(pid, refunds, observed_at)
            return HttpResponse(status=200)
        except Exception:
            logger.exception('Refund needs reconciliation; Stripe should retry')
            return HttpResponse(status=503)
