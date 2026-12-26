"""Read-only, permission-checked shop sales reporting from verified SEK order snapshots."""
from datetime import datetime, time, timedelta
from decimal import Decimal
from django import template
from django.db.models import Count, Sum, Q
from django.db.models.functions import TruncDate
from django.utils import timezone
from checkout.models import Order, OrderLineItem, orders_for_environment
from django.conf import settings

register = template.Library()
ZERO = Decimal('0.00')


def paid_orders():
    return orders_for_environment(Order.objects.filter(payment_status=Order.PaymentStatus.PAID,
                                payment_currency__iexact='sek'))


def can_view_sales(user):
    return user.is_authenticated and user.is_staff and (
        user.has_perm('checkout.view_order') or user.has_perm('checkout.change_order'))


@register.inclusion_tag('admin/sales_dashboard.html', takes_context=True)
def sales_dashboard(context):
    request = context.get('request')
    if not request or not can_view_sales(request.user):
        return {'allowed':False}
    days = {'7':7,'30':30,'90':90}.get(request.GET.get('sales_period'),30)
    zone = timezone.get_current_timezone()
    today = timezone.localdate()
    start = today-timedelta(days=days-1)
    end = today+timedelta(days=1)
    def midnight(day):
        return timezone.make_aware(datetime.combine(day,time.min),zone)
    period = paid_orders().filter(date__gte=midnight(start),date__lt=midnight(end))
    totals = period.aggregate(orders=Count('pk'),gross=Sum('grand_total'),goods=Sum('order_total'),delivery=Sum('delivery_cost'),refunds=Sum('refunded_total'))
    gross = totals['gross'] or ZERO
    orders = totals['orders']
    previous = paid_orders().filter(date__gte=midnight(start-timedelta(days=days)),date__lt=midnight(start)).aggregate(gross=Sum('grand_total'))['gross'] or ZERO
    daily = {r['day']:r for r in period.annotate(day=TruncDate('date',tzinfo=zone))
             .values('day').annotate(gross=Sum('grand_total'),orders=Count('pk')).order_by('day')}
    step = 7 if days == 90 else 1
    points = []
    cursor=start
    while cursor < end:
        stop=min(cursor+timedelta(days=step),end)
        dates=[cursor+timedelta(days=i) for i in range((stop-cursor).days)]
        total=sum((daily[d]['gross'] for d in dates if d in daily),ZERO)
        count=sum(daily[d]['orders'] for d in dates if d in daily)
        points.append({'date':cursor,'end':stop-timedelta(days=1),'gross':total,'orders':count})
        cursor=stop
    maximum=max((p['gross'] for p in points),default=ZERO)
    max_count=max((p['orders'] for p in points),default=0)
    every=max(1,(len(points)+6)//7)
    for i,point in enumerate(points):
        point['height']=max(1,int(point['gross']/maximum*100)) if maximum>0 and point['gross']>0 else 0
        point['count_height']=max(1,int(point['orders']/max_count*100)) if max_count and point['orders']>0 else 0
        point['label']=i%every==0 or i==len(points)-1
    line_items=OrderLineItem.objects.filter(order__in=period)
    unit_count=line_items.aggregate(units=Sum('quantity'))['units'] or 0
    best=list(line_items.values('product_id','product__name','product__sku')
              .annotate(units=Sum('quantity'),total=Sum('lineitem_total'))
              .order_by('-units','-total','product_id')[:8])
    status=orders_for_environment(Order.objects.all()).aggregate(review=Count('pk',filter=Q(payment_status='review')),
                                  pending=Count('pk',filter=Q(payment_status='pending')),
                                  legacy=Count('pk',filter=Q(payment_status='legacy')))
    return {'allowed':True,'public_test_sales':settings.PUBLIC_CHECKOUT_TEST_MODE,'days':days,'start':start,'today':today,'gross':gross,'orders':orders,
            'goods':totals['goods'] or ZERO,'delivery':totals['delivery'] or ZERO,
            'refunds': totals['refunds'] or ZERO,'net_collected': gross - (totals['refunds'] or ZERO),
            'average': gross/orders if orders else ZERO, 'units':unit_count,'points':points,
            'maximum':maximum,'max_count':max_count,'previous':previous,'change':((gross-previous)/previous*100) if previous>0 else None,
            'best':best,'status':status,'recent':period.order_by('-date','-pk')[:5],'step':step}
