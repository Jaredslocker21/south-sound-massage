from django.contrib import admin
from django import forms
from django.urls import reverse
from django.utils.html import format_html

from .models import TherapistProfile, CommunityPost, CommunityReply


@admin.action(description='Approve selected entries', permissions=['change'])
def approve(modeladmin, request, queryset):
    queryset.update(approved=True)


@admin.action(description='Return selected entries to pending', permissions=['change'])
def unapprove(modeladmin, request, queryset):
    queryset.update(approved=False)


class ProfileAdminForm(forms.ModelForm):
    class Meta:
        model = TherapistProfile
        fields = '__all__'
        widgets = {'photo': forms.FileInput()}


@admin.register(TherapistProfile)
class TherapistProfileAdmin(admin.ModelAdmin):
    form = ProfileAdminForm
    list_display = ['display_name', 'specialty', 'city', 'country', 'approved', 'directory_visible']
    list_filter = ['approved', 'directory_visible', 'specialty', 'country']
    search_fields = ['display_name', 'city', 'postal_code', 'user__username']
    autocomplete_fields = ['user']
    actions = [approve, unapprove]
    readonly_fields = ['created_at', 'photo_preview']

    @admin.display(description='Current photo')
    def photo_preview(self, obj):
        if obj.pk and obj.photo:
            return format_html('<img src="{}" alt="Profile photo" width="100">', reverse('community:photo', args=[obj.pk]))
        return 'No photo'


@admin.register(CommunityPost)
class CommunityPostAdmin(admin.ModelAdmin):
    list_display = ['title', 'author', 'topic', 'approved', 'created_at']
    list_filter = ['approved', 'topic', 'created_at']
    search_fields = ['title', 'body', 'author__display_name']
    autocomplete_fields = ['author']
    exclude = ['likes']
    actions = [approve, unapprove]
    readonly_fields = ['created_at']


@admin.register(CommunityReply)
class CommunityReplyAdmin(admin.ModelAdmin):
    list_display = ['post', 'author', 'approved', 'created_at']
    list_filter = ['approved', 'created_at']
    search_fields = ['body', 'author__display_name', 'post__title']
    autocomplete_fields = ['author', 'post']
    actions = [approve, unapprove]
    readonly_fields = ['created_at']
