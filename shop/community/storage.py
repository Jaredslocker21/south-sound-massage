"""Private profile images must never be exposed through the shop media URL."""
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.core.exceptions import ValidationError


class PrivatePhotoStorage(FileSystemStorage):
    def url(self, name):
        raise ValueError('Community photos are served by a permission-checked view.')


def private_photo_storage():
    return PrivatePhotoStorage(location=settings.BASE_DIR / 'community_media')


def photo_path(instance, filename):
    return f'profiles/{uuid4().hex}{Path(filename).suffix.lower()}'


def validate_photo_size(file):
    if file.size > 5 * 1024 * 1024:
        raise ValidationError('Please choose an image under 5 MB.')
