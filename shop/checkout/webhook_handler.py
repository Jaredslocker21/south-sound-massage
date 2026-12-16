import logging
from django.http import HttpResponse
from .payment_service import CheckoutError, finalize_payment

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
