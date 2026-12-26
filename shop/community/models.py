from django.conf import settings
from django.core.validators import FileExtensionValidator, URLValidator
from django.db import models
from django_countries.fields import CountryField

from .storage import private_photo_storage, photo_path, validate_photo_size


def normalize_postal_code(value):
    return ''.join(char for char in value.upper() if char.isalnum())


class TherapistProfile(models.Model):
    class Specialty(models.TextChoices):
        MEDICAL = 'medical', 'Medical massage'
        SPORTS = 'sports', 'Sports massage'
        WELLNESS = 'wellness', 'Wellness massage'
        PHYSIO = 'physio', 'Physiotherapy'
        NAPRAPATHY = 'naprapathy', 'Naprapathy'
        OSTEOPATHY = 'osteopathy', 'Osteopathy'
        CHIROPRACTIC = 'chiropractic', 'Chiropractic'
        OTHER = 'other', 'Other bodywork'

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='therapist_profile')
    display_name = models.CharField(max_length=100)
    specialty = models.CharField(max_length=20, choices=Specialty.choices)
    city = models.CharField(max_length=100)
    postal_code = models.CharField(max_length=20)
    country = CountryField(default='SE')
    qualifications = models.CharField(max_length=250, blank=True)
    bio = models.TextField(max_length=1200, blank=True)
    website = models.URLField(blank=True, validators=[URLValidator(schemes=['http', 'https'])])
    booking_url = models.URLField(blank=True, validators=[URLValidator(schemes=['http', 'https'])])
    photo = models.ImageField(
        storage=private_photo_storage, upload_to=photo_path, blank=True,
        validators=[FileExtensionValidator(['jpg', 'jpeg', 'png', 'webp']), validate_photo_size],
    )
    directory_visible = models.BooleanField(default=False, help_text='List my professional profile in the public directory.')
    approved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['display_name', 'pk']
        verbose_name = 'Therapist profile'
        verbose_name_plural = 'Therapist profiles'

    def save(self, *args, **kwargs):
        self.postal_code = normalize_postal_code(self.postal_code)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.display_name


class CommunityPost(models.Model):
    class Topic(models.TextChoices):
        DISCUSSION = 'discussion', 'Discussion'
        PRACTICE = 'practice', 'Professional practice'
        RESOURCES = 'resources', 'Resources'
        EVENTS = 'events', 'Events'
        OPPORTUNITIES = 'opportunities', 'Opportunities'

    author = models.ForeignKey(TherapistProfile, on_delete=models.CASCADE, related_name='posts')
    topic = models.CharField(max_length=20, choices=Topic.choices)
    title = models.CharField(max_length=150)
    body = models.TextField(max_length=3000)
    approved = models.BooleanField(default=False)
    likes = models.ManyToManyField(TherapistProfile, related_name='liked_posts', blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-pk']
        verbose_name = 'Community post'
        verbose_name_plural = 'Community posts'

    def __str__(self):
        return self.title


class CommunityReply(models.Model):
    post = models.ForeignKey(CommunityPost, on_delete=models.CASCADE, related_name='replies')
    author = models.ForeignKey(TherapistProfile, on_delete=models.CASCADE, related_name='replies')
    body = models.TextField(max_length=1500)
    approved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'pk']
        verbose_name = 'Community reply'
        verbose_name_plural = 'Community replies'

    def __str__(self):
        return f'Reply by {self.author}'
