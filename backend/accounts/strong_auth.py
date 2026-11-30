"""Credential primitives and session policy for the account security endpoints."""
from datetime import timedelta
from hashlib import sha256
from secrets import token_hex, token_urlsafe
from uuid import UUID

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from django.conf import settings
from django.contrib.auth import login
from django.middleware.csrf import get_token, rotate_token
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
import pyotp
from rest_framework.exceptions import APIException
from rest_framework.permissions import BasePermission

from .models import AccountRecovery, AccountSecurity
from .services import audit

CHALLENGE_TTL = timedelta(minutes=5)
RECOVERY_TTL = timedelta(minutes=30)
STEP_UP_SECONDS = 300
PREAUTH = 'security_preauth'
RECOVERY = 'security_recovery'
PENDING = 'security_pending_factor'
NOTICES = ('mfa_enrolled', 'mfa_replaced', 'mfa_removed', 'mfa_recovery_requested', 'mfa_recovery_approved',
           'mfa_recovery_completed', 'mfa_recovery_codes_changed', 'password_changed', 'account_updated',
           'sessions_revoked', 'mfa_enrollment_authorized')


class StepUpRequired(APIException):
    status_code = 403
    default_detail = 'Verify your password and a fresh authenticator code in Account security.'
    default_code = 'step_up_required'


class CredentialWrite(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated or (
            request.method in ('POST', 'PUT') and hasattr(view, request.method.lower())
        )


def privileged(user):
    return (user.is_active and (user.is_staff or user.is_superuser or user.user_permissions.exists()
            or user.groups.filter(permissions__isnull=False).exists()))


def step_up_valid(request):
    session = request.session
    when = session.get('security_step_up')
    return (session.get('security_level') == 'mfa' and type(when) is int
            and 0 <= int(timezone.now().timestamp()) - when <= STEP_UP_SECONDS
            and session.get('account_version') == request.user.session_version)


def require_step_up(request):
    if settings.MFA_MODE != 'off' or request.session.get('security_level') == 'mfa':
        if not step_up_valid(request):
            raise StepUpRequired


def cipher():
    if not settings.MFA_KEYS:
        raise ValueError('MFA key unavailable')
    return MultiFernet([Fernet(key) for key in settings.MFA_KEYS])


def seal(user_id, seed):
    return cipher().encrypt(f'{user_id}:{seed}'.encode('ascii'))


def totp_step(user_id, encrypted, otp, now, previous=-1):
    try:
        identity, seed = cipher().decrypt(bytes(encrypted)).decode('ascii').split(':', 1)
        if identity != str(user_id):
            return None
        totp = pyotp.TOTP(seed)
        current = int(now.timestamp()) // 30
        return next((step for step in (current, current - 1, current + 1)
                     if step > previous and constant_time_compare(totp.at(step * 30), otp)), None)
    except (InvalidToken, ValueError, TypeError):
        return None


def token_digest(value):
    return sha256(value.encode('ascii')).hexdigest()


def recovery_digest(user_id, value):
    return salted_hmac('accounts.mfa.recovery.v1', f'{user_id}:{value}', algorithm='sha256').hexdigest()


def current_token(digest, expiry, supplied, now):
    return bool(digest and expiry and expiry > now and isinstance(supplied, str)
                and constant_time_compare(digest, token_digest(supplied)))


def clear_pending(state):
    state.pending_factor, state.pending_digest, state.pending_until = b'', '', None
    state.challenge_digest, state.challenge_until = '', None


def clear_enrollment(state):
    state.enrollment_digest, state.enrollment_until = '', None


def clear_authorizations(state):
    clear_pending(state)
    clear_enrollment(state)


def revoke_security_claims(user):
    AccountSecurity.objects.filter(user=user).update(
        pending_factor=b'', pending_digest='', pending_until=None,
        challenge_digest='', challenge_until=None, enrollment_digest='', enrollment_until=None,
    )
    AccountRecovery.objects.filter(user=user, status__in=('PENDING', 'APPROVED')).update(status='CLOSED')


def authorize_enrollment(user, state, actor=None):
    token = token_urlsafe(32)
    clear_authorizations(state)
    state.enrollment_digest = token_digest(token)
    state.enrollment_until = timezone.now() + RECOVERY_TTL
    state.save()
    user.session_version += 1
    user.save(update_fields=['session_version'])
    AccountRecovery.objects.filter(user=user, status__in=('PENDING', 'APPROVED')).update(status='CLOSED')
    audit(actor, 'mfa_enrollment_authorized', user.pk, restore=state.restore_pending)
    return token


def issue_recovery_codes(state):
    codes = [token_hex(12) for _ in range(8)]
    state.recovery_digests = [recovery_digest(state.user_id, code) for code in codes]
    return codes


def consume_totp(state, otp, now):
    if state is None or not state.factor or state.restore_pending:
        return False
    step = totp_step(state.user_id, state.factor, otp, now, state.last_step)
    if step is None:
        return False
    state.last_step = step
    state.save(update_fields=['last_step'])
    return True


def complete_login(request, user, *, strong):
    request.session.flush()
    login(request, user, backend='django.contrib.auth.backends.ModelBackend')
    request.session['account_version'] = user.session_version
    request.session['security_level'] = 'mfa' if strong else 'password'
    audit(user, 'login', user.pk, authentication='mfa' if strong else 'password')
    return get_token(request)


def begin_login(request, user):
    security = AccountSecurity.objects.filter(user=user).first()
    if security and security.restore_pending and not security.enrollment_digest:
        return 'unavailable'
    stage = 'challenge' if security and security.factor and not security.restore_pending else None
    authorized = (settings.MFA_MODE != 'off' and security and security.enrollment_digest
                  and security.enrollment_until and security.enrollment_until > timezone.now())
    if stage is None and authorized:
        stage = 'enrollment'
    if stage is None and ((security and security.restore_pending)
                          or (settings.MFA_MODE == 'enforced' and privileged(user))):
        return 'unavailable'
    if stage is None:
        return None
    nonce = token_urlsafe(32)
    clear_pending(security)
    security.challenge_digest = token_digest(nonce)
    security.challenge_until = timezone.now() + CHALLENGE_TTL
    security.save()
    request.session.flush()
    request.session[PREAUTH] = {'user': str(user.pk), 'version': user.session_version, 'nonce': nonce,
                               'stage': stage, 'auth_hash': user.get_session_auth_hash(),
                               'expires': int(security.challenge_until.timestamp())}
    rotate_token(request)
    audit(user, 'mfa_challenge_started', user.pk, stage=stage)
    return stage


def challenge_matches(state, claim, now):
    return (state is not None and (not state.restore_pending or claim.get('stage') == 'enrollment') and
            current_token(state.challenge_digest, state.challenge_until, claim.get('nonce'), now))


def authorization_version(recovery):
    reviewer = recovery.reviewer
    return (reviewer and reviewer.is_active and reviewer.session_version == recovery.reviewer_version
            and reviewer.has_perm('accounts.manage_accounts'))


def session_status(request):
    now = timezone.now()
    claim = request.session.get(PREAUTH) or {}
    stage = claim.get('stage') if claim.get('expires', 0) > int(now.timestamp()) else None
    recovery = request.session.get(RECOVERY) or {}
    if recovery.get('id') and recovery.get('expires', 0) > int(now.timestamp()):
        status = AccountRecovery.objects.filter(pk=UUID(recovery['id']), expires_at__gt=now).values_list('status', flat=True).first()
        stage = {'PENDING': 'recovery_pending', 'APPROVED': 'recovery_approved'}.get(status)
    strong = request.session.get('security_level') == 'mfa'
    enrolled = strong or (
        request.user.is_authenticated and settings.MFA_MODE != 'off' and
        AccountSecurity.objects.filter(user=request.user, restore_pending=False).exclude(factor=b'').exists()
    )
    return {'mode': settings.MFA_MODE, 'stage': stage, 'strong': strong,
            'enrolled': enrolled,
            'step_up': request.user.is_authenticated and step_up_valid(request)}


def quarantine_restored_security():
    """Caller clears sessions in the same coordinated restore transaction."""
    AccountRecovery.objects.filter(status__in=('PENDING', 'APPROVED')).update(status='CLOSED')
    AccountSecurity.objects.all().update(pending_factor=b'', pending_digest='', pending_until=None,
        challenge_digest='', challenge_until=None, enrollment_digest='', enrollment_until=None, recovery_digests=[])
    AccountSecurity.objects.exclude(factor=b'').update(restore_pending=True)
