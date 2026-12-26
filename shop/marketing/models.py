"""Marketing planning and recorded analytics; no outbound service calls."""
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.db import models
from django.utils import timezone


class Platform(models.Model):
    class Kind(models.TextChoices):
        SOCIAL = 'social', 'Social media'
        EMAIL = 'email', 'Email'
        WEBSITE = 'website', 'Website'
        OTHER = 'other', 'Other'

    name = models.CharField(max_length=100, unique=True)
    kind = models.CharField(max_length=12, choices=Kind.choices)
    account_name = models.CharField(max_length=120, blank=True,
                                    help_text='Public handle or account name; never enter credentials.')
    public_url = models.URLField(blank=True, validators=[URLValidator(schemes=['http', 'https'])])
    active = models.BooleanField(default=True, help_text='Available for planning; not an external account connection.')
    notes = models.TextField(blank=True, max_length=1000)

    class Meta:
        ordering = ['name']
        verbose_name = 'Platform'
        verbose_name_plural = 'Platforms'

    def clean(self):
        super().clean()
        if self.pk and Platform.objects.filter(pk=self.pk).exclude(kind=self.kind).exists():
            if self.daily_metrics.exists():
                raise ValidationError({'kind': 'Create another platform instead of changing the kind after recording analytics.'})

    def __str__(self):
        return self.name


class Campaign(models.Model):
    class Status(models.TextChoices):
        PLANNED = 'planned', 'Planned'
        ACTIVE = 'active', 'Active'
        COMPLETED = 'completed', 'Completed'
        ARCHIVED = 'archived', 'Archived'

    name = models.CharField(max_length=150)
    objective = models.TextField(max_length=1500, blank=True)
    start_date = models.DateField()
    end_date = models.DateField(blank=True, null=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PLANNED)
    products = models.ManyToManyField('products.Product', blank=True, related_name='marketing_campaigns',
                                      help_text='Products featured by this campaign; no changes to price or stock.')

    class Meta:
        ordering = ['-start_date', 'name']
        constraints = [
            models.CheckConstraint(condition=models.Q(end_date__isnull=True) | models.Q(end_date__gte=models.F('start_date')),
                                   name='marketing_campaign_valid_dates'),
        ]

    def clean(self):
        super().clean()
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError({'end_date': 'End date cannot precede the start date.'})

    def __str__(self):
        return self.name


class Content(models.Model):
    class Origin(models.TextChoices):
        HUMAN = 'human', 'Human draft'
        LOCAL_AI = 'local_ai', 'Local AI suggestion'

    class Status(models.TextChoices):
        DRAFT = 'draft', 'Draft / needs review'
        APPROVED = 'approved', 'Approved for manual publishing'
        PUBLISHED = 'published', 'Published or sent externally'

    campaign = models.ForeignKey(Campaign, blank=True, null=True, on_delete=models.SET_NULL, related_name='content')
    platform = models.ForeignKey(Platform, on_delete=models.PROTECT, related_name='content')
    title = models.CharField(max_length=180, verbose_name='Post title / email subject')
    body = models.TextField(max_length=15000, help_text='Draft caption, message or email body. Do not include recipient lists.')
    destination_url = models.URLField(blank=True, validators=[URLValidator(schemes=['http', 'https'])],
                                      help_text='Optional product or campaign link.')
    origin = models.CharField(max_length=12, choices=Origin.choices, default=Origin.HUMAN)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    scheduled_at = models.DateTimeField(blank=True, null=True, verbose_name='Planned publication',
                                        help_text='Planning only: nothing is automatically sent or posted.')
    published_at = models.DateTimeField(blank=True, null=True, verbose_name='Actual external publication')
    published_url = models.URLField(blank=True, validators=[URLValidator(schemes=['http', 'https'])],
                                    help_text='Optional link to the social post after external publication.')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-pk']
        constraints = [
            models.CheckConstraint(condition=models.Q(status='published', published_at__isnull=False) |
                                   (~models.Q(status='published') & models.Q(published_at__isnull=True)),
                                   name='marketing_content_publication_status'),
        ]

    def clean(self):
        super().clean()
        if self.status == self.Status.PUBLISHED and not self.published_at:
            raise ValidationError({'published_at': 'Record the actual external publication or sending time.'})
        if self.status != self.Status.PUBLISHED and self.published_at:
            raise ValidationError({'published_at': 'Only externally published content can have a publication time.'})
        if self.published_at and self.published_at > timezone.now():
            raise ValidationError({'published_at': 'Actual publication cannot be in the future.'})

    def __str__(self):
        return self.title


class DailyMetric(models.Model):
    """Manual daily account or campaign report; blank signifies unavailable, not zero."""
    platform = models.ForeignKey(Platform, on_delete=models.PROTECT, related_name='daily_metrics')
    campaign = models.ForeignKey(Campaign, blank=True, null=True, on_delete=models.PROTECT, related_name='daily_metrics',
                                 help_text='Leave blank for the whole platform account. Select a campaign only for campaign-attributed results.')
    date = models.DateField(default=timezone.localdate)
    impressions = models.PositiveBigIntegerField(null=True, blank=True,
                                                  help_text='Daily impressions/views; do not enter cumulative totals.')
    engagements = models.PositiveBigIntegerField(null=True, blank=True, help_text='Daily reactions, comments, shares or equivalent.')
    link_clicks = models.PositiveBigIntegerField(null=True, blank=True, help_text='Daily link clicks.')
    followers = models.PositiveBigIntegerField(null=True, blank=True, help_text='End-of-day follower/subscriber count; not summed.')
    emails_delivered = models.PositiveBigIntegerField(null=True, blank=True, help_text='Email deliveries reported for this day.')
    email_opens = models.PositiveBigIntegerField(null=True, blank=True, help_text='Opens reported for this day. No open-rate calculation.')
    email_clicks = models.PositiveBigIntegerField(null=True, blank=True, help_text='Email link clicks reported for this day.')
    notes = models.CharField(max_length=300, blank=True, help_text='Report source or reporting context; no personal data.')
    recorded_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date', 'platform__name']
        constraints = [
            models.UniqueConstraint(fields=['platform', 'date'], condition=models.Q(campaign__isnull=True),
                                    name='marketing_daily_platform_unique'),
            models.UniqueConstraint(fields=['platform', 'campaign', 'date'], condition=models.Q(campaign__isnull=False),
                                    name='marketing_daily_campaign_unique'),
        ]
        verbose_name = 'Daily analytics'
        verbose_name_plural = 'Daily analytics'

    def clean(self):
        super().clean()
        if self.date and self.date > timezone.localdate():
            raise ValidationError({'date': 'Daily analytics cannot be recorded for a future date.'})
        fields = ['impressions', 'engagements', 'link_clicks', 'followers', 'emails_delivered', 'email_opens', 'email_clicks']
        if all(getattr(self, field) is None for field in fields):
            raise ValidationError('Enter at least one reported metric. Use zero only when the actual count is zero.')
        if self.campaign_id and self.followers is not None:
            raise ValidationError({'followers': 'Follower totals belong to account-level reports, not campaign reports.'})
        if self.platform_id and self.platform.kind != Platform.Kind.EMAIL:
            if any(getattr(self, name) is not None for name in ('emails_delivered', 'email_opens', 'email_clicks')):
                raise ValidationError('Email-specific metrics require an email platform.')
        if self.platform_id and self.platform.kind == Platform.Kind.EMAIL:
            if any(getattr(self, name) is not None for name in ('impressions', 'engagements', 'link_clicks')):
                raise ValidationError('Use the email-specific fields for an email platform.')

    def __str__(self):
        return f'{self.platform} · {self.date}'
