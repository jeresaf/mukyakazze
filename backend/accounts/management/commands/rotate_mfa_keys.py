"""Rewrap live authenticator ciphertext under the first configured Fernet key."""
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import AccountSecurity, User
from accounts.services import audit
from accounts.strong_auth import cipher


class Command(BaseCommand):
    help = 'Check active-key coverage, or rewrap enrolled and pending MFA factors transactionally.'

    def add_arguments(self, parser):
        parser.add_argument('--apply', action='store_true')

    @transaction.atomic
    def handle(self, *args, apply, **options):
        if settings.MFA_MODE != 'enforced' or not settings.MFA_KEYS:
            raise CommandError('Enforced MFA and a current key are required.')
        active = Fernet(settings.MFA_KEYS[0])
        ring = cipher()
        count = 0
        ids = AccountSecurity.objects.values_list('user_id', flat=True)
        try:
            # Use the same account lock and ordering as enrolment and recovery.
            for user in User.objects.select_for_update().filter(pk__in=ids).order_by('pk'):
                state = AccountSecurity.objects.get(user=user)
                changed = []
                for field in ('factor', 'pending_factor'):
                    token = bytes(getattr(state, field))
                    if not token:
                        continue
                    identity, _ = ring.decrypt(token).decode('ascii').split(':', 1)
                    if identity != str(user.pk):
                        raise ValueError('Account binding mismatch')
                    try:
                        active.decrypt(token)
                    except InvalidToken:
                        if not apply:
                            raise
                        setattr(state, field, ring.rotate(token))
                        changed.append(field)
                    count += 1
                if changed:
                    state.save(update_fields=changed)
        except (InvalidToken, UnicodeError, ValueError):
            raise CommandError('MFA keys could not verify all credentials. Retain the previous keys.') from None
        if apply:
            audit(None, 'mfa_keys_rewrapped', checked_ciphertexts=count)
        self.stdout.write(f'Verified {count} MFA ciphertexts against the current key.')
