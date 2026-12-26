from datetime import timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase, RequestFactory
from django.urls import reverse
from django.utils import timezone
from checkout.models import Order, OrderLineItem
from checkout.templatetags.sales_dashboard import sales_dashboard
from products.models import Product


class SalesDashboardTests(TestCase):
    def setUp(self):
        U=get_user_model()
        self.admin=U.objects.create_superuser('sales-admin','admin@example.invalid','test-pass-12345')
        self.staff=U.objects.create_user('product-only',password='test-pass-12345',is_staff=True)
        self.staff.user_permissions.add(Permission.objects.get(codename='change_product'))
        self.product=Product.objects.create(name='Example massage oil',sku='T-1',price=100,inventory=4,description='Oil',alt_tag='Oil')

    def make_order(self,pid,status='paid',currency='sek',when=None,base='100',shipping='10',qty=1):
        order=Order.objects.create(stripe_pid=pid,payment_status=status,payment_currency=currency,
            full_name='Test Buyer',email='private@example.invalid',phone_number='123456',
            country='SE',postcode='12345',town_or_city='Lund',street_address1='Test street',
            order_total=Decimal(base),delivery_cost=Decimal(shipping),grand_total=Decimal(base)+Decimal(shipping))
        if when:
            Order.objects.filter(pk=order.pk).update(date=when)
        OrderLineItem.objects.bulk_create([OrderLineItem(order=order,product=self.product,quantity=qty,lineitem_total=Decimal(base))])
        return order

    def summary(self,period='7', user=None):
        request=RequestFactory().get('/admin/',{'sales_period':period})
        request.user=user or self.admin
        return sales_dashboard({'request':request})

    def test_paid_totals_exclude_legacy_pending_review_and_non_sek(self):
        self.make_order('pi_paid',qty=2,base='200')
        self.make_order('pi_pending',status='pending')
        self.make_order('pi_review',status='review')
        self.make_order('pi_legacy',status='legacy')
        self.make_order('pi_eur',currency='eur')
        self.make_order('pi_older',when=timezone.now()-timedelta(days=12))
        summary=self.summary()
        self.assertEqual(summary['gross'],Decimal('210'))
        self.assertEqual(summary['orders'],1)
        self.assertEqual(summary['units'],2)
        self.assertEqual(summary['best'][0]['total'],Decimal('200'))
        self.assertEqual(sum(p['gross'] for p in summary['points']),Decimal('210'))
        self.assertEqual(summary['status'],{'review':1,'pending':1,'legacy':1})
        self.assertEqual(summary['previous'],Decimal('110'))
        self.assertEqual(len(self.summary('90')['points']),13)

    def test_no_sales_and_permission(self):
        self.assertEqual(self.summary()['gross'],Decimal('0'))
        self.assertFalse(self.summary(user=self.staff)['allowed'])
        self.client.force_login(self.staff)
        self.assertNotContains(self.client.get(reverse('admin:index')),'Sales overview')

    def test_dashboard_render_and_export(self):
        paid=self.make_order('pi_paid')
        pending=self.make_order('pi_pending',status='pending')
        self.client.force_login(self.admin)
        response=self.client.get(reverse('admin:index'), {'sales_period':'7'})
        self.assertContains(response,'Sales overview')
        self.assertContains(response,'110.00 SEK')
        self.assertContains(response,'Example massage oil')
        self.assertNotContains(response,'private@example.invalid')
        sales = self.client.get(reverse('admin:checkout_sales'), {'sales_period': '7'})
        self.assertContains(sales, '110.00 SEK')
        self.assertContains(sales, 'Example massage oil')
        self.assertNotContains(sales, 'private@example.invalid')
        response=self.client.post(reverse('admin:checkout_order_changelist'),{
            'action':'export_verified_sales','_selected_action':[paid.pk,pending.pk]})
        self.assertEqual(response.status_code,200)
        self.assertIn('text/csv',response['Content-Type'])
        self.assertContains(response,paid.order_number)
        self.assertNotContains(response,pending.order_number)
        self.assertNotContains(response,'private@example.invalid')
