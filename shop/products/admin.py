from django.urls import path
from .bulk_import import import_products
from .image_upload import upload_product_images
from django.contrib import admin
from .models import Product, Category, Supplier, SupplierListing
from .supplier_import import import_supplier_csv

# Register your models here.


class ProductAdmin(admin.ModelAdmin):
    change_list_template = 'admin/products/product/change_list.html'

    def get_urls(self):
        return [
            path('bulk-import/', self.admin_site.admin_view(self.bulk_import_view), name='products_product_bulk_import'),
            path('image-upload/', self.admin_site.admin_view(self.image_upload_view), name='products_product_image_upload'),
        ] + super().get_urls()

    def image_upload_view(self, request):
        return upload_product_images(self, request)

    def bulk_import_view(self, request):
        return import_products(self, request)

    list_display = (
        'name',
        'category',
        'fulfillment_type',
        'alt_tag',
        'inventory',
        'package_size',
        'units_per_pack',
        'sku',
        'price',
        'rating',
        'image',
        'clearance',
        'deals'

    )

    ordering = ('name',)
    search_fields = ('name', 'sku')
    list_filter = ('category', 'fulfillment_type', 'clearance', 'deals')
    list_per_page = 50


class CategoryAdmin(admin.ModelAdmin):
    list_display = (
        'friendly_name',
        'name',
    )


admin.site.register(Product, ProductAdmin)
admin.site.register(Category, CategoryAdmin)
@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ('name', 'reference', 'country', 'active')
    search_fields = ('name', 'reference')
    list_filter = ('active', 'country')


@admin.register(SupplierListing)
class SupplierListingAdmin(admin.ModelAdmin):
    change_list_template = 'admin/products/supplierlisting/change_list.html'
    list_display = ('supplier_sku','title','supplier','product','supplier_stock','supplier_cost_sek','store_price','supplier_availability','reviewed','last_feed_update')
    list_filter = ('supplier','reviewed')
    search_fields = ('supplier_sku','title','product__sku','product__name')
    autocomplete_fields = ('product','supplier')
    readonly_fields = ('last_feed_update','updated_at')
    list_select_related = ('supplier','product')
    list_per_page = 50


    @admin.display(description='Shop price (SEK)')
    def store_price(self, obj):
        return obj.product.price if obj.product else None

    @admin.display(description='Supplier availability (staging)')
    def supplier_availability(self, obj):
        if obj.supplier_cost_sek == 0:
            return 'Not sellable'
        if obj.supplier_stock == 0:
            return 'Out of stock'
        if obj.supplier_stock is None or obj.supplier_cost_sek is None:
            return 'Unknown'
        return 'Stock reported — not activated'

    def get_urls(self):
        return [path('stage-csv/', self.admin_site.admin_view(self.stage_csv), name='products_supplierlisting_stage_csv')] + super().get_urls()

    def stage_csv(self, request):
        return import_supplier_csv(self, request)
