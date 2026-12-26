from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator


class Category(models.Model):

    class Meta:
        verbose_name_plural = 'Categories'

    name = models.CharField(
        max_length=254
    )
    friendly_name = models.CharField(
        max_length=254,
        blank=True,
        null=True,
    )

    def __str__(self):
        return self.name

    def get_friendly_name(self):
        return self.friendly_name


class Product(models.Model):
    class FulfillmentType(models.TextChoices):
        PHYSICAL = 'physical', 'Physical product (ships)'
        SERVICE = 'service', 'Service (no shipping)'

    fulfillment_type = models.CharField(max_length=8, choices=FulfillmentType.choices,
        default=FulfillmentType.PHYSICAL, help_text='Services are purchased without shipping; appointments are arranged separately.')
    category = models.ForeignKey(
        'Category', null=True, blank=True, on_delete=models.SET_NULL)
    sku = models.CharField(max_length=254, null=True, blank=True)
    name = models.CharField(max_length=254)
    description = models.TextField()
    price = models.DecimalField(max_digits=6, decimal_places=2)
    rating = models.DecimalField(
        max_digits=6, decimal_places=2, null=True, blank=True)
    image_url = models.URLField(max_length=1024, null=True, blank=True)
    image = models.ImageField(null=True, blank=True)
    alt_tag = models.CharField(max_length=254)
    clearance = models.BooleanField(default=False, null=True, blank=True)
    deals = models.BooleanField(default=False, null=True, blank=True)
    inventory = models.PositiveSmallIntegerField(
        null=False,
        blank=False,
        default=0,
    )

    package_size = models.CharField(max_length=100, blank=True,
                                    help_text='Confirmed sales unit, e.g. 500 ml or 6 rolls.')
    units_per_pack = models.PositiveSmallIntegerField(null=True, blank=True,
        validators=[MinValueValidator(1)],
        help_text='Number of pieces in one saleable package, if applicable. Inventory counts packages.')

    def __str__(self):
        return self.name

class Supplier(models.Model):
    """Supplier metadata only. API credentials and private feed URLs stay outside Git and the database."""
    name = models.CharField(max_length=120, unique=True)
    reference = models.CharField(max_length=80, unique=True, help_text='Internal supplier identifier, e.g. DROPXL-SE.')
    country = models.CharField(max_length=2, blank=True, help_text='Two-letter target market code.')
    notes = models.TextField(blank=True, help_text='Do not store access tokens or private feed URLs here.')
    active = models.BooleanField(default=False, help_text='Administrative label only; does not activate supplier checkout or orders.')

    class Meta:
        ordering = ('name',)

    def __str__(self):
        return self.name


class SupplierListing(models.Model):
    """Staged supplier catalogue entry. Never used as local sellable inventory."""
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name='listings')
    supplier_sku = models.CharField(max_length=120)
    title = models.CharField(max_length=254)
    product = models.ForeignKey(Product, null=True, blank=True, on_delete=models.SET_NULL,
                                related_name='supplier_listings', help_text='Optional manual SKU mapping to an existing shop product.')
    supplier_stock = models.PositiveIntegerField(null=True, blank=True, validators=[MaxValueValidator(1000000000)])
    supplier_cost_sek = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True,
                                           validators=[MinValueValidator(0)])
    package_size = models.CharField(max_length=100, blank=True)
    reviewed = models.BooleanField(default=False, help_text='Reviewed mapping/metadata; does not publish or enable supplier fulfilment.')
    last_feed_update = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('supplier__name', 'supplier_sku')
        constraints = [models.UniqueConstraint(fields=('supplier', 'supplier_sku'), name='unique_supplier_sku')]

    def __str__(self):
        return f'{self.supplier} / {self.supplier_sku}'
