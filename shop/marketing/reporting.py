"""Small, deterministic reports. Missing measurements are visibly distinct from zero."""
from datetime import timedelta

from django.db.models import Count, Sum
from django.utils import timezone

from .models import Campaign, Content, DailyMetric, Platform

METRICS = (
    ('impressions', 'Impressions / views'),
    ('engagements', 'Engagements'),
    ('link_clicks', 'Social / website link clicks'),
    ('emails_delivered', 'Email deliveries'),
    ('email_opens', 'Email opens'),
    ('email_clicks', 'Email clicks'),
)


def marketing_report(request):
    today = timezone.localdate()
    days = {'7': 7, '30': 30, '90': 90}.get(request.GET.get('period'), 30)
    start = today - timedelta(days=days - 1)
    platform_id = request.GET.get('platform', '')
    # Validate filter parameters; never trust a malformed integer in a query.
    platform = None
    if platform_id.isascii() and platform_id.isdecimal() and len(platform_id) <= 18:
        platform = Platform.objects.filter(pk=int(platform_id)).first()
    campaign_id = request.GET.get('campaign', '')
    campaign = None
    if campaign_id.isascii() and campaign_id.isdecimal() and len(campaign_id) <= 18:
        campaign = Campaign.objects.filter(pk=int(campaign_id)).first()
    # Do not double count campaign reports and whole-account reports.
    records = DailyMetric.objects.filter(date__range=(start, today), campaign=campaign)
    if platform:
        records = records.filter(platform=platform)
    aggregates = {field: Sum(field) for field, _ in METRICS}
    totals = records.aggregate(**aggregates, reports=Count('pk'))
    daily = {r['date']: r for r in records.order_by().values('date').annotate(**aggregates)}
    dates = [start + timedelta(days=n) for n in range(days)]
    # Weekly buckets for the longer window; keep missing-data buckets as None.
    step = 7 if days == 90 else 1
    charts = []
    for field, label in METRICS:
        if totals[field] is None:
            continue
        points = []
        for i in range(0, len(dates), step):
            bucket = dates[i:i + step]
            values = [daily[d][field] for d in bucket if d in daily and daily[d][field] is not None]
            points.append({'date': bucket[0], 'end': bucket[-1], 'value': sum(values) if values else None})
        maximum = max((point['value'] or 0 for point in points), default=0)
        every = max(1, (len(points) + 5) // 6)
        for i, point in enumerate(points):
            value = point['value']
            point['height'] = max(1, round(value / maximum * 100)) if value and maximum else 0
            point['label'] = i % every == 0 or i == len(points) - 1
        charts.append({'field': field, 'label': label, 'total': totals[field], 'maximum': maximum, 'points': points})
    breakdown = list(records.order_by().values('platform_id', 'platform__name', 'platform__kind')
                     .annotate(**aggregates, reports=Count('pk')).order_by('platform__name'))
    # Followers/subscribers are a point-in-time measurement, never an additive total.
    latest = {}
    followers = records.filter(followers__isnull=False).order_by('platform_id', '-date').values('platform_id', 'date', 'followers')
    for row in followers:
        latest.setdefault(row['platform_id'], row)
    for row in breakdown:
        row['followers'] = latest.get(row['platform_id'])
    content = Content.objects.none()
    if request.user.has_perm('marketing.view_content') or request.user.has_perm('marketing.change_content'):
        content = Content.objects.filter(status__in=[Content.Status.DRAFT, Content.Status.APPROVED]).select_related('platform', 'campaign')
        if platform:
            content = content.filter(platform=platform)
        if campaign:
            content = content.filter(campaign=campaign)
        content = content.order_by('scheduled_at', '-created_at')[:12]
    return {
        'start': start, 'today': today, 'days': days, 'step': step,
        'platform': platform, 'platforms': Platform.objects.all(),
        'campaign': campaign, 'campaigns': Campaign.objects.all(),
        'report_count': totals['reports'], 'charts': charts, 'breakdown': breakdown,
        'content_queue': content,
    }
