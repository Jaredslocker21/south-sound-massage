from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from products.models import Product
from .models import Order
from .payment_service import cart_snapshot, record_refund, CheckoutError
from .views import _payment_mode


@override_settings(PUBLIC_HOSTING=False, STRIPE_CURRENCY='sek',
    STRIPE_PUBLIC_KEY='pk_test_example', STRIPE_SECRET_KEY='sk_test_example',
    STRIPE_WH_SECRET='whsec_example',
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend', DEFAULT_FROM_EMAIL='test@example.invalid')
class Phase3Tests(TestCase):
    def setUp(self):
        self.service = Product.objects.create(name='60-minute massage', price=Decimal('200.00'),
            fulfillment_type='service', inventory=3, description='Demo', alt_tag='Test')
        self.physical = Product.objects.create(name='Towel',price=Decimal('20.00'),inventory=5,description='Demo',alt_tag='Test')
        self.contact = {'full_name':'Test Buyer','email':'buyer@example.invalid','phone_number':'0701234567','country':'SE'}

    def set_cart(self, items=None):
        session=self.client.session
        session['cart'] = items or {str(self.service.pk):1}
        session['checkout_cart']=session['cart']
        session['checkout_client_secret']='pi_phase3_secret_session'
        session.save()

    @staticmethod
    def intent(status='requires_payment_method', amount=20000):
        return SimpleNamespace(id='pi_phase3',status=status,amount=amount,amount_received=amount,
                               currency='sek',client_secret='pi_phase3_secret_session',livemode=False)

    def prepare(self):
        self.set_cart()
        with patch('checkout.views._stripe_intent',return_value=self.intent()):
            return self.client.post(reverse('cache_checkout_data'), {**self.contact, 'client_secret':'pi_phase3_secret_session'})

    def test_service_no_shipping_and_mixed_cart_physical_subtotal(self):
        self.assertEqual(cart_snapshot({str(self.service.pk):1})[-2:], (Decimal('0'),Decimal('200')))
        self.assertEqual(cart_snapshot({str(self.service.pk):1,str(self.physical.pk):1})[-2:], (Decimal('2'),Decimal('222')))
        self.set_cart()
        self.assertContains(self.client.get(reverse('view_cart')), 'Not required')

    @patch('checkout.views.stripe.PaymentIntent.create')
    def test_payment_element_and_dynamic_methods(self, create):
        self.set_cart()
        create.return_value=self.intent()
        response=self.client.get(reverse('checkout'))
        self.assertContains(response,'id="payment-element"')
        self.assertContains(response,'Stripe sandbox')
        self.assertNotContains(response,'name="street_address1"')
        self.assertNotIn('payment_method_types', create.call_args.kwargs)
        self.assertNotIn('automatic_payment_methods', create.call_args.kwargs)
        self.assertNotContains(response, 'noimage.png')
        self.assertEqual(create.call_args.kwargs['amount'],20000)

    @override_settings(PHASE3_SANDBOX=True)
    @patch('checkout.views.stripe.PaymentIntent.create')
    def test_sandbox_defaults_to_sweden(self, create):
        self.set_cart();create.return_value=self.intent()
        response = self.client.get(reverse('checkout'))
        self.assertEqual(str(response.context['order_form'].initial['country']), 'SE')
        self.assertNotIn('payment_method_types', create.call_args.kwargs)

    @override_settings(STRIPE_PUBLIC_KEY='pk_live_example', STRIPE_SECRET_KEY='sk_live_example')
    @patch('checkout.views.stripe.PaymentIntent.create')
    def test_live_keys_blocked_in_development(self, create):
        self.set_cart()
        self.assertIsNone(_payment_mode())
        self.assertContains(self.client.get(reverse('checkout')),'Online payment is currently unavailable')
        create.assert_not_called()

    @override_settings(STRIPE_PUBLIC_KEY='pk_test_example', STRIPE_SECRET_KEY='sk_live_example')
    def test_mixed_credentials_blocked(self):
        self.assertIsNone(_payment_mode())

    def test_prepare_service_without_address_and_private_return(self):
        response=self.prepare()
        self.assertEqual(response.status_code,200,response.content)
        order=Order.objects.get()
        self.assertFalse(order.requires_shipping)
        self.assertEqual(order.delivery_cost,0)
        self.assertEqual(order.grand_total,200)
        self.assertEqual(response.json()['return_url'],reverse('checkout_return',args=[order.order_number]))
        self.assertEqual(self.client_class().get(response.json()['return_url']).status_code,404)

    @patch('checkout.views._stripe_intent')
    def test_return_verifies_provider_not_query_and_is_idempotent(self, retrieve):
        response=self.prepare(); url=response.json()['return_url']; order=Order.objects.get()
        retrieve.return_value=self.intent('succeeded')
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.client.get(url+'?redirect_status=failed&payment_intent=pi_other').status_code,302)
            self.client.get(url+'?redirect_status=succeeded')
        retrieve.assert_called_once_with('pi_phase3')
        order.refresh_from_db();self.service.refresh_from_db()
        self.assertEqual(order.payment_status,'paid');self.assertEqual(self.service.inventory,2)
        self.assertEqual(len(mail.outbox),1);self.assertIn('No shipping is required',mail.outbox[0].body)
        success=self.client.get(reverse('checkout_success',args=[order.order_number]))
        self.assertContains(success,'arrange your appointment');self.assertNotContains(success,'Address 1')
        self.assertFalse(self.client.session.get('cart'))

    @patch('checkout.views._stripe_intent')
    def test_untrusted_success_query_cannot_mark_processing_paid(self,retrieve):
        response=self.prepare();retrieve.return_value=self.intent('processing')
        self.client.get(response.json()['return_url']+'?redirect_status=succeeded')
        self.assertEqual(Order.objects.get().payment_status,'pending')
        self.service.refresh_from_db();self.assertEqual(self.service.inventory,3)

    @patch('checkout.views.stripe.PaymentIntent.create')
    @patch('checkout.views._stripe_intent')
    def test_refresh_reuses_prepared_intent_instead_of_double_charge(self,retrieve,create):
        self.prepare();retrieve.return_value=self.intent()
        self.assertEqual(self.client.get(reverse('checkout')).status_code,200)
        create.assert_not_called();self.assertEqual(Order.objects.count(),1)

    @patch('checkout.views.stripe.PaymentIntent.create')
    @patch('checkout.views._stripe_intent')
    def test_processing_payment_returns_to_existing_order(self,retrieve,create):
        self.prepare();retrieve.return_value=self.intent('processing')
        self.assertRedirects(self.client.get(reverse('checkout')),reverse('checkout_return',args=[Order.objects.get().order_number]),fetch_redirect_response=False)
        create.assert_not_called()

    def test_refund_reconciliation_only_success_and_no_restock(self):
        self.prepare();order=Order.objects.get();Order.objects.filter(pk=order.pk).update(payment_status='paid')
        base={'payment_intent':'pi_phase3','currency':'sek','amount':5000}
        refunds=[dict(base,id='re_1',status='succeeded'),dict(base,id='re_2',status='pending')]
        observed=timezone.now()
        record_refund('pi_phase3', refunds, observed)
        record_refund('pi_phase3', refunds, observed)
        order.refresh_from_db();self.assertEqual(order.refunded_total,50); self.assertEqual(order.net_paid_total,150)
        record_refund('pi_phase3',[], observed-timedelta(seconds=1))
        order.refresh_from_db();self.assertEqual(order.refunded_total,50)
        self.service.refresh_from_db();self.assertEqual(self.service.inventory,3)
        with self.assertRaises(CheckoutError):record_refund('pi_phase3',[dict(base,id='re_3',status='succeeded',amount=20001)])

    @patch('checkout.webhooks.stripe.Webhook.construct_event')
    def test_live_webhook_rejected_in_test_mode(self, construct):
        construct.return_value={'type':'payment_intent.succeeded','livemode':True}
        self.assertEqual(self.client.post(reverse('webhook'),data='{}',content_type='application/json').status_code,400)

    def signed_event(self,event_type,obj):
        import hashlib, hmac, json, time
        payload=json.dumps({'id':'evt_phase3','object':'event','type':event_type,
                            'livemode':False,'data':{'object':obj}})
        stamp=int(time.time())
        signature=hmac.new(b'whsec_example',f'{stamp}.{payload}'.encode(),hashlib.sha256).hexdigest()
        return self.client.post(reverse('webhook'),data=payload,content_type='application/json',
                                HTTP_STRIPE_SIGNATURE=f't={stamp},v1={signature}')

    def test_signed_webhook_finalizes_once(self):
        self.prepare()
        intent={'id':'pi_phase3','object':'payment_intent','livemode':False,'status':'succeeded',
                'amount':20000,'amount_received':20000,'currency':'sek'}
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.signed_event('payment_intent.succeeded',intent).status_code,200)
            self.assertEqual(self.signed_event('payment_intent.succeeded',intent).status_code,200)
        self.assertEqual(Order.objects.get().payment_status,'paid')
        self.service.refresh_from_db();self.assertEqual(self.service.inventory,2)
        self.assertEqual(len(mail.outbox),1)

    @patch('checkout.webhook_handler.stripe.Refund.list')
    def test_signed_refund_webhook_reconciles_real_status_from_api(self,refund_list):
        self.prepare();Order.objects.update(payment_status='paid')
        refund_list.return_value.auto_paging_iter.return_value=iter([
            {'id':'re_test','payment_intent':'pi_phase3','currency':'sek','amount':20000,'status':'succeeded'}])
        result=self.signed_event('charge.refunded',{'id':'ch_test','object':'charge','payment_intent':'pi_phase3'})
        self.assertEqual(result.status_code,200)
        self.assertEqual(Order.objects.get().refunded_total,200)
        self.assertEqual(Order.objects.get().refund_status,'Fully refunded')
        refund_list.assert_called_once_with(payment_intent='pi_phase3',limit=100)

    @patch('checkout.views._stripe_intent')
    def test_mixed_cart_still_requires_shipping_details(self,retrieve):
        self.set_cart({str(self.service.pk):1,str(self.physical.pk):1})
        retrieve.return_value=self.intent(amount=22200)
        response=self.client.post(reverse('cache_checkout_data'), {**self.contact, 'client_secret':'pi_phase3_secret_session'})
        self.assertEqual(response.status_code,400)
        self.assertFalse(Order.objects.exists())
