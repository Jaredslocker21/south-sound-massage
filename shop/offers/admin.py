"""Visual administration for the three existing promotional banner slots."""

from pathlib import Path

from django import forms
from django.contrib import admin
from django.contrib.admin.utils import unquote
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404, HttpResponseNotAllowed
from django.urls import path, reverse
from django.utils.html import format_html

from .models import Offers


class PromotionalBannerForm(forms.ModelForm):
    class Meta:
        model = Offers
        fields = (
            'slider_img1', 'caption1',
            'slider_img2', 'caption2',
            'slider_img3', 'caption3',
        )
        labels = {
            'slider_img1': 'Image', 'caption1': 'Caption',
            'slider_img2': 'Image', 'caption2': 'Caption',
            'slider_img3': 'Image', 'caption3': 'Caption',
        }
        help_texts = {
            'slider_img1': 'Upload an image or keep the current one.',
            'slider_img2': 'Upload an image or keep the current one.',
            'slider_img3': 'Upload an image or keep the current one.',
        }


@admin.register(Offers)
class OffersAdmin(admin.ModelAdmin):
    """Retain the existing model, URLs, native actions and save permissions."""

    form = PromotionalBannerForm
    change_list_template = 'admin/offers/offers/change_list.html'
    change_form_template = 'admin/offers/offers/change_form.html'
    list_display = ('banner_set', 'banner_1', 'banner_2', 'banner_3')
    list_display_links = ('banner_set',)
    ordering = ('pk',)
    search_fields = ('caption1', 'caption2', 'caption3')
    list_per_page = 12

    readonly_fields = ('preview_1', 'preview_2', 'preview_3')
    fieldsets = (
        ('Banner 1', {'fields': ('preview_1', 'slider_img1', 'caption1'),
                      'classes': ('ssm-marketing-slot',)}),
        ('Banner 2', {'fields': ('preview_2', 'slider_img2', 'caption2'),
                      'classes': ('ssm-marketing-slot',)}),
        ('Banner 3', {'fields': ('preview_3', 'slider_img3', 'caption3'),
                      'classes': ('ssm-marketing-slot',)}),
    )

    class Media:
        css = {'all': ('css/admin/marketing.css',)}
        js = ('js/admin/marketing-preview.js',)

    def get_urls(self):
        # A permission-checked preview works for every stored banner set,
        # even when DEBUG=False and the public media URL is restricted.
        return [
            path(
                '<path:object_id>/banner-preview/<int:slot>/',
                self.admin_site.admin_view(self.banner_preview),
                name='offers_offers_banner_preview',
            ),
        ] + super().get_urls()

    def banner_preview(self, request, object_id, slot):
        if request.method not in ('GET', 'HEAD'):
            return HttpResponseNotAllowed(['GET', 'HEAD'])
        if slot not in (1, 2, 3):
            raise Http404
        obj = self.get_object(request, unquote(object_id))
        if obj is None:
            raise Http404
        if not self.has_view_or_change_permission(request, obj):
            raise PermissionDenied
        image = getattr(obj, f'slider_img{slot}')
        if not image:
            raise Http404
        types = {
            '.jpg': 'image/jpeg',
            '.jpeg': 'image/jpeg',
            '.png': 'image/png',
            '.webp': 'image/webp',
            '.gif': 'image/gif',
        }
        mime = types.get(Path(image.name).suffix.lower())
        if mime is None:
            raise Http404
        try:
            response = FileResponse(image.open('rb'), content_type=mime)
        except (OSError, ValueError):
            raise Http404
        response['X-Content-Type-Options'] = 'nosniff'
        return response

    def _preview(self, obj, slot):
        image = getattr(obj, f'slider_img{slot}', None) if obj else None
        src = ''
        if image and obj.pk:
            src = reverse(
                'admin:offers_offers_banner_preview',
                args=(obj.pk, slot),
                current_app=self.admin_site.name,
            )
        # Empty placeholders and actual images use the same structure.
        if src:
            return format_html(
                '<div class="ssm-banner-preview" data-banner-slot="{}">'
                '<img data-banner-image src="{}" alt="Banner {} preview" loading="lazy">'
                '<span data-banner-empty hidden>No image uploaded</span></div>',
                slot, src, slot,
            )
        return format_html(
            '<div class="ssm-banner-preview" data-banner-slot="{}">'
            '<img data-banner-image alt="Banner {} preview" hidden>'
            '<span data-banner-empty>No image uploaded</span></div>',
            slot, slot,
        )

    def _card(self, obj, slot):
        image = getattr(obj, f'slider_img{slot}')
        caption = getattr(obj, f'caption{slot}')
        return format_html(
            '<div class="ssm-banner-card">{}'
            '<div class="ssm-banner-copy"><strong>{}</strong>'
            '<span class="ssm-banner-status">{}</span></div></div>',
            self._preview(obj, slot),
            caption or 'No caption entered',
            'Image saved' if image else 'Image missing',
        )

    @admin.display(description='Banner set', ordering='pk')
    def banner_set(self, obj):
        return f'Banner set #{obj.pk}'

    @admin.display(description='Banner 1')
    def banner_1(self, obj):
        return self._card(obj, 1)

    @admin.display(description='Banner 2')
    def banner_2(self, obj):
        return self._card(obj, 2)

    @admin.display(description='Banner 3')
    def banner_3(self, obj):
        return self._card(obj, 3)

    @admin.display(description='Image preview')
    def preview_1(self, obj):
        return self._preview(obj, 1)

    @admin.display(description='Image preview')
    def preview_2(self, obj):
        return self._preview(obj, 2)

    @admin.display(description='Image preview')
    def preview_3(self, obj):
        return self._preview(obj, 3)
