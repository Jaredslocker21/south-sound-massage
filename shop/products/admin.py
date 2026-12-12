from django.urls import path
from .bulk_import import import_products
from .image_upload import upload_product_images
from django.contrib import admin
from .models import Product, Category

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
        'alt_tag',
        'inventory',
        'sku',
        'price',
        'rating',
        'image',
        'clearance',
        'deals'

    )

    ordering = ('name',)


class CategoryAdmin(admin.ModelAdmin):
    list_display = (
        'friendly_name',
        'name',
    )


admin.site.register(Product, ProductAdmin)
admin.site.register(Category, CategoryAdmin)