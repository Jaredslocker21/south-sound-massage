"""Read-only account diagnostics; no passwords, addresses or hashes printed."""
from allauth.account.models import EmailAddress
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q

from profiles.models import UserProfile


class Command(BaseCommand):
    help = 'Check account state by username or email without changing credentials.'

    def add_arguments(self, parser):
        parser.add_argument('identifier')

    def handle(self, *args, **options):
        identifier = options['identifier'].strip()
        if not identifier:
            raise CommandError('Enter an account username or email.')
        matches = list(get_user_model().objects.filter(
            Q(username__iexact=identifier) | Q(email__iexact=identifier)
        )[:2])
        if len(matches) != 1:
            raise CommandError('Account not found.' if not matches else
                               'More than one account matches. Use its unique username.')
        user = matches[0]
        emails = EmailAddress.objects.filter(user=user)
        self.stdout.write(f'Active: {user.is_active}')
        self.stdout.write(f'Usable password set: {user.has_usable_password()}')
        self.stdout.write(f'Email stored on user account: {bool(user.email)}')
        self.stdout.write(f'Email verification required: {settings.ACCOUNT_EMAIL_VERIFICATION}')
        self.stdout.write(f'Any verified email: {emails.filter(verified=True).exists()}')
        self.stdout.write(f'User email verified: {bool(user.email and emails.filter(verified=True, email__iexact=user.email).exists())}')
        self.stdout.write(f'Shop profile exists: {UserProfile.objects.filter(user=user).exists()}')
        self.stdout.write(f'Staff: {user.is_staff}')
        self.stdout.write(f'Superuser: {user.is_superuser}')
        self.stdout.write(f'SMTP credentials configured: {bool(settings.EMAIL_HOST_USER and settings.EMAIL_HOST_PASSWORD)}')
        self.stdout.write('This does not test a password or send email. No account data changed.')
