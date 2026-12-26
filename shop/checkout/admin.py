import csv
from django.contrib import admin
from django.http import HttpResponse, Http404
from django.shortcuts import get_object_or_404
from django.utils.html import format_html
from django.urls import reverse
from django.core.exceptions import PermissionDenied
from django.template.response import TemplateResponse
from django.urls import path
from .templatetags.sales_dashboard import can_view_sales
from django.utils import timezone
from django.conf import settings
from .models import Order, OrderLineItem, PUBLIC_TEST_ORDER_PREFIX


class OrderLineItemAdminInline(admin.TabularInline):
    model = OrderLineItem
    fields = ('product', 'item_sku', 'quantity', 'unit_price', 'lineitem_total')
    readonly_fields = fields

    @admin.display(description='SKU')
    def item_sku(self, obj):
        return obj.product.sku or '—'

    @admin.display(description='Unit price (SEK)')
    def unit_price(self, obj):
        if not obj.quantity:
            return '—'
        return f'{obj.lineitem_total / obj.quantity:.2f}'
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


class OrderEnvironmentFilter(admin.SimpleListFilter):
    title = 'Payment environment'
    parameter_name = 'environment'

    def lookups(self, request, model_admin):
        return [('test', 'Sandbox test'), ('normal', 'Normal orders')]

    def queryset(self, request, queryset):
        if self.value() == 'test':
            return queryset.filter(order_number__startswith=PUBLIC_TEST_ORDER_PREFIX)
        if self.value() == 'normal':
            return queryset.exclude(order_number__startswith=PUBLIC_TEST_ORDER_PREFIX)
        return queryset


class OrderAdmin(admin.ModelAdmin):
    @admin.display(description='Environment')
    def environment(self, obj):
        return 'TEST — no money' if obj.is_public_test else 'Normal'

    @admin.display(description='Payment confirmation')
    def printable_confirmation(self, obj):
        if not obj or obj.payment_status != Order.PaymentStatus.PAID:
            return 'Available after payment verification'
        return format_html('<a href="{}">View / print confirmation</a>',
                           reverse('admin:checkout_order_confirmation', args=[obj.pk]))

    inlines = (OrderLineItemAdminInline,)

    readonly_fields = ('printable_confirmation', 'environment', 'order_number', 'user_profile', 'date',
                       'delivery_cost', 'order_total',
                       'grand_total', 'original_cart',
                       'stripe_pid', 'payment_status', 'payment_currency', 'payment_review_reason', 'save_delivery_info',
                       'requires_shipping', 'refund_status', 'refunded_total', 'refund_updated_at', 'net_paid_total')

    fieldsets = (
        ('Order information', {'fields': (
            ('order_number', 'date'), ('environment', 'user_profile', 'requires_shipping'),
        )}),
        ('Customer and delivery', {'fields': (
            ('full_name', 'email'), ('phone_number', 'country'),
            ('postcode', 'town_or_city'), ('street_address1', 'street_address2'),
        )}),
        ('Payment and totals', {'fields': (
            ('payment_status', 'payment_currency'),
            ('order_total', 'delivery_cost', 'grand_total'),
            ('refund_status', 'refunded_total', 'net_paid_total'),
            ('stripe_pid', 'refund_updated_at'), 'payment_review_reason', 'printable_confirmation',
        )}),
        ('Checkout snapshot', {'classes': ('collapse',), 'fields': (
            'original_cart', 'save_delivery_info',
        )}),
    )

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        if obj is not None and not obj.requires_shipping:
            # Service orders were intentionally purchased without these addresses.
            for name in ('postcode', 'town_or_city', 'street_address1', 'street_address2'):
                if name in form.base_fields:
                    form.base_fields[name].required = False
        return form

    list_display = ('order_number', 'date', 'full_name',
                    'order_total', 'delivery_cost',
                    'grand_total', 'payment_status', 'refund_status', 'refunded_total', 'environment')
    list_filter = (OrderEnvironmentFilter, 'payment_status', 'requires_shipping', 'payment_currency', 'date')
    date_hierarchy = 'date'
    actions = ['export_verified_sales']
    search_fields = ('order_number', 'stripe_pid', 'email')

    @admin.action(description='Export selected verified SEK sales (CSV)', permissions=['view'])
    def export_verified_sales(self, request, queryset):
        response = HttpResponse(content_type='text/csv; charset=utf-8')
        response['Content-Disposition'] = 'attachment; filename="south-sound-verified-sales.csv"'
        response.write('\ufeff')
        writer = csv.writer(response)
        writer.writerow(['order_number','order_date','product_total_sek','delivery_sek','gross_paid_total_sek','refunded_total_sek','net_collected_sek'])
        for order in queryset.exclude(order_number__startswith=PUBLIC_TEST_ORDER_PREFIX).filter(payment_status=Order.PaymentStatus.PAID,payment_currency__iexact='sek').order_by('date').iterator():
            # Order numbers generated by Django are UUID hex; protect imported arbitrary identifiers.
            number = str(order.order_number)
            if number.startswith(('=','+','-','@','\t','\r','\n')):
                number = "'" + number
            writer.writerow([number,timezone.localtime(order.date).isoformat(),order.order_total,order.delivery_cost,order.grand_total,order.refunded_total,order.net_paid_total])
        return response

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        # Individual tagged orders only, after test mode is disabled. No bulk delete.
        return bool(obj and obj.is_public_test and not settings.PUBLIC_CHECKOUT_TEST_MODE
                    and super().has_delete_permission(request, obj))

    ordering = ('-date',)

    def get_urls(self):
        return [
            path('<int:order_id>/confirmation/', self.admin_site.admin_view(self.confirmation_view),
                 name='checkout_order_confirmation'),
            path('sales/', self.admin_site.admin_view(self.sales_view),
                 name='checkout_sales'),
        ] + super().get_urls()

    def confirmation_view(self, request, order_id):
        order = get_object_or_404(self.get_queryset(request).prefetch_related('lineitems__product'),
                                  pk=order_id, payment_status=Order.PaymentStatus.PAID)
        if not self.has_view_or_change_permission(request, order):
            raise Http404
        return TemplateResponse(request, 'checkout/payment_confirmation.html', {
            'order': order, 'admin_confirmation': True,
        })

    def sales_view(self, request):
        if not can_view_sales(request.user):
            raise PermissionDenied
        context = {
            **self.admin_site.each_context(request),
            'title': 'Sales',
        }
        return TemplateResponse(request, 'admin/checkout/sales.html', context)



admin.site.register(Order, OrderAdmin)