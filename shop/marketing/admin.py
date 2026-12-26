from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.template.response import TemplateResponse
from django.urls import path

from .models import Campaign, Content, DailyMetric, Platform
from .reporting import marketing_report


@admin.register(Platform)
class PlatformAdmin(admin.ModelAdmin):
    list_display = ['name', 'kind', 'account_name', 'active']
    list_filter = ['kind', 'active']
    search_fields = ['name', 'account_name']
    fields = ['name', 'kind', 'account_name', 'public_url', 'active', 'notes']


@admin.register(Campaign)
class CampaignAdmin(admin.ModelAdmin):
    list_display = ['name', 'status', 'start_date', 'end_date']
    list_filter = ['status', 'start_date']
    search_fields = ['name', 'objective']
    autocomplete_fields = ['products']
    actions = ['start_campaigns', 'complete_campaigns']

    @admin.action(description='Mark selected planned campaigns active (planning only)', permissions=['change'])
    def start_campaigns(self, request, queryset):
        count = queryset.filter(status=Campaign.Status.PLANNED).update(status=Campaign.Status.ACTIVE)
        self.message_user(request, f'{count} campaign(s) marked active. No content was sent or posted.', messages.SUCCESS)

    @admin.action(description='Mark selected active campaigns completed', permissions=['change'])
    def complete_campaigns(self, request, queryset):
        count = queryset.filter(status=Campaign.Status.ACTIVE).update(status=Campaign.Status.COMPLETED)
        self.message_user(request, f'{count} campaign(s) marked completed.', messages.SUCCESS)


@admin.register(Content)
class ContentAdmin(admin.ModelAdmin):
    list_display = ['title', 'platform', 'campaign', 'origin', 'status', 'scheduled_at', 'published_at']
    list_filter = ['platform__kind', 'platform', 'origin', 'status', 'campaign']
    search_fields = ['title', 'body', 'campaign__name']
    autocomplete_fields = ['platform', 'campaign']
    readonly_fields = ['created_at']
    actions = ['approve_drafts']

    @admin.action(description='Approve selected drafts for manual publication', permissions=['change'])
    def approve_drafts(self, request, queryset):
        count = queryset.filter(status=Content.Status.DRAFT).update(status=Content.Status.APPROVED)
        self.message_user(request, f'{count} draft(s) approved. No content was sent or posted.', messages.SUCCESS)

    def get_readonly_fields(self, request, obj=None):
        fields = list(super().get_readonly_fields(request, obj))
        if not self.has_change_permission(request, obj):
            fields += ['status', 'published_at', 'published_url']
        return fields

    def save_model(self, request, obj, form, change):
        if not change and not self.has_change_permission(request):
            obj.status = Content.Status.DRAFT
            obj.published_at = None
            obj.published_url = ''
        super().save_model(request, obj, form, change)

    fieldsets = [
        ('Content', {'fields': ['platform', 'campaign', 'title', 'body', 'destination_url', 'origin']}),
        ('Human review and external publishing', {'fields': ['status', 'scheduled_at', 'published_at', 'published_url', 'created_at']}),
    ]


@admin.register(DailyMetric)
class DailyMetricAdmin(admin.ModelAdmin):
    list_display = ['platform', 'campaign', 'date', 'impressions', 'engagements', 'link_clicks', 'followers',
                    'emails_delivered', 'email_opens', 'email_clicks']
    list_filter = ['platform', 'campaign', 'date']
    date_hierarchy = 'date'
    search_fields = ['platform__name', 'campaign__name', 'notes']
    autocomplete_fields = ['platform', 'campaign']
    readonly_fields = ['recorded_at']
    change_list_template = 'admin/marketing/dailymetric/change_list.html'
    fieldsets = [
        ('Daily report', {'fields': ['platform', 'campaign', 'date', 'notes', 'recorded_at']}),
        ('Social / website', {'fields': ['impressions', 'engagements', 'link_clicks']}),
        ('Audience size', {'fields': ['followers']}),
        ('Email', {'fields': ['emails_delivered', 'email_opens', 'email_clicks']}),
    ]

    def get_urls(self):
        return [
            path('analytics/', self.admin_site.admin_view(self.analytics_view), name='marketing_analytics'),
        ] + super().get_urls()

    def analytics_view(self, request):
        if not self.has_view_or_change_permission(request):
            raise PermissionDenied
        context = {**self.admin_site.each_context(request), 'title': 'Marketing analytics', **marketing_report(request)}
        return TemplateResponse(request, 'admin/marketing/analytics.html', context)
