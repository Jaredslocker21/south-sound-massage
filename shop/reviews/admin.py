from django.contrib import admin
from .models import Reviews


class ReviewAdmin(admin.ModelAdmin):
    list_display = ('title', 'product', 'name', 'posted_by', 'created_on')
    search_fields = ('title', 'name', 'product__name')
    list_filter = ('created_on',)


admin.site.register(Reviews, ReviewAdmin)
