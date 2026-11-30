from getpass import getpass
import sys

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import AccountSecurity, User
from accounts.services import audit
from accounts.strong_auth import authorize_enrollment


class Command(BaseCommand):
    help = 'Issue a one-time authorization for initial MFA setup or approved emergency recovery.'

    def add_arguments(self, parser):
        parser.add_argument('email')
        parser.add_argument('--recover', action='store_true', help='Reauthorize an account with an existing factor.')
        parser.add_argument('--reset-password', action='store_true', help='Prompt for a replacement password.')

    def handle(self, email, recover, reset_password, **options):
        if settings.MFA_MODE == 'off':
            raise CommandError('Enable MFA before authorizing enrollment.')
        if not sys.stdin.isatty() or not sys.stdout.isatty():
            raise CommandError('Use a private interactive terminal.')
        if reset_password and not recover:
            raise CommandError('Password replacement requires the emergency recovery procedure.')
        password = None
        if reset_password:
            password = getpass('New temporary password: ')
            if password != getpass('Repeat temporary password: '):
                raise CommandError('Passwords differ.')
        with transaction.atomic():
            try:
                user = User.objects.select_for_update().get(email__iexact=email.strip(), is_active=True)
            except User.DoesNotExist as exc:
                raise CommandError('Active account not found.') from exc
            state, _ = AccountSecurity.objects.get_or_create(user=user)
            if bool(state.factor or state.restore_pending) != recover:
                raise CommandError('Use emergency recovery for an existing factor, and initial enrollment otherwise.')
            if password is not None:
                try:
                    validate_password(password, user)
                except ValidationError as exc:
                    raise CommandError(' '.join(exc.messages)) from exc
                if user.check_password(password):
                    raise CommandError('Choose a different password.')
                user.set_password(password)
                user.save(update_fields=['password'])
                audit(None, 'password_changed', user.pk, operator=True)
            if recover:
                state.restore_pending = True
                state.recovery_digests = []
            authorization = authorize_enrollment(user, state)
        self.stdout.write(authorization)
