import uuid

from django.db import models
from django.db.models import Sum, Q
from cart.contexts import delivery_for
from django.conf import settings

from django_countries.fields import CountryField

from products.models import Product
from profiles.models import UserProfile


PUBLIC_TEST_ORDER_PREFIX = 'TEST-'


def orders_for_environment(queryset):
    if settings.PUBLIC_CHECKOUT_TEST_MODE:
        return queryset.filter(order_number__startswith=PUBLIC_TEST_ORDER_PREFIX)
    return queryset.exclude(order_number__startswith=PUBLIC_TEST_ORDER_PREFIX)


class Order(models.Model):
    @property
    def is_public_test(self):
        return self.order_number.startswith(PUBLIC_TEST_ORDER_PREFIX)

    @staticmethod
    def public_test_order_number():
        return PUBLIC_TEST_ORDER_PREFIX + uuid.uuid4().hex.upper()[:27]

    class PaymentStatus(models.TextChoices):
        LEGACY = 'legacy', 'Historical — not verified by new flow'
        PENDING = 'pending', 'Awaiting payment'
        PAID = 'paid', 'Payment verified'
        REVIEW = 'review', 'Manual review required'

    payment_status = models.CharField(max_length=12, choices=PaymentStatus.choices,
                                      default=PaymentStatus.LEGACY, db_index=True)
    payment_currency = models.CharField(max_length=3, blank=True, default='')
    payment_review_reason = models.CharField(max_length=180, blank=True, default='')
    save_delivery_info = models.BooleanField(default=False)
    requires_shipping = models.BooleanField(default=True)
    # Store only verified amounts and provider IDs, never card/bank details.
    refunded_total = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    refund_updated_at = models.DateTimeField(null=True, blank=True)

    @property
    def net_paid_total(self):
        return self.grand_total - self.refunded_total if self.payment_status == self.PaymentStatus.PAID else 0

    @property
    def refund_status(self):
        if not self.refunded_total:
            return 'Not refunded'
        return 'Fully refunded' if self.refunded_total >= self.grand_total else 'Partially refunded'

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['stripe_pid'],
                                    condition=~Q(stripe_pid='') & ~Q(payment_status='legacy'),
                                    name='checkout_unique_active_stripe_pid')
        ]

    order_number = models.CharField(max_length=32, null=False, editable=False)
    user_profile = models.ForeignKey(UserProfile, on_delete=models.SET_NULL,
                                     null=True, blank=True,
                                     related_name='orders')
    full_name = models.CharField(max_length=50, null=False, blank=False)
    email = models.EmailField(max_length=254, null=False, blank=False)
    phone_number = models.CharField(max_length=20, null=False, blank=False)
    country = CountryField(blank_label='Country *', null=False, blank=False)
    postcode = models.CharField(max_length=20, null=True, blank=True)
    town_or_city = models.CharField(max_length=40, null=False, blank=False)
    street_address1 = models.CharField(max_length=80, null=False, blank=False)
    street_address2 = models.CharField(max_length=80, null=True, blank=True)
    date = models.DateTimeField(auto_now_add=True)
    delivery_cost = models.DecimalField(max_digits=6, decimal_places=2,
                                        null=False, default=0)
    order_total = models.DecimalField(max_digits=10, decimal_places=2,
                                      null=False, default=0)
    grand_total = models.DecimalField(max_digits=10, decimal_places=2,
                                      null=False, default=0)
    original_cart = models.TextField(null=False, blank=False, default='')
    stripe_pid = models.CharField(max_length=254, null=False,
                                  blank=False, default='')

    def _generate_order_number(self):
        """
        Generate a random, unique order number using UUID
        """
        return uuid.uuid4().hex.upper()

    def update_total(self):
        """
        Update grand total each time a line item is added,
        accounting for delivery costs.
        """
        self.order_total = self.lineitems.aggregate(Sum(
                                 'lineitem_total'))['lineitem_total__sum'] or 0
        if self.payment_status != self.PaymentStatus.LEGACY:
            return  # preserve the verified checkout price snapshot
        self.delivery_cost = delivery_for(self.order_total)
        self.grand_total = self.order_total + self.delivery_cost
        self.save()

    def save(self, *args, **kwargs):
        """
        Override the original save method to set the order number
        if it hasn't been set already.
        """
        if not self.order_number:
            self.order_number = self._generate_order_number()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.order_number


class OrderLineItem(models.Model):
    order = models.ForeignKey(Order, null=False, blank=False,
                              on_delete=models.CASCADE,
                              related_name='lineitems')
    product = models.ForeignKey(Product, null=False, blank=False,
                                on_delete=models.PROTECT)
    quantity = models.IntegerField(null=False, blank=False, default=0)
    lineitem_total = models.DecimalField(max_digits=6,
                                         decimal_places=2, null=False,
                                         blank=False, editable=False)

    def save(self, *args, **kwargs):
        """
        Override the original save method to set the lineitem total
        and update the order total.
        """
        self.lineitem_total = self.product.price * self.quantity
        super().save(*args, **kwargs)

    def __str__(self):
        return f'SKU {self.product.sku} on order {self.order.order_number}'
