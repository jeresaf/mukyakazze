"""Account security flows. Credential writes are serialized on the user row."""
from secrets import token_urlsafe

import pyotp
from django.conf import settings
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django.middleware.csrf import get_token, rotate_token
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.generics import get_object_or_404
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import AccountRecovery, AccountSecurity, AuditEvent, User
from .network import login_client_address
from .serializers import AuditOutput, StrictSerializer, UserOutput
from .services import allow_login, audit
from .strong_auth import (
    CHALLENGE_TTL, CredentialWrite, NOTICES, PENDING, PREAUTH, RECOVERY, RECOVERY_TTL,
    authorization_version, authorize_enrollment, challenge_matches, clear_authorizations, complete_login,
    consume_totp, current_token, issue_recovery_codes, privileged, recovery_digest,
    require_step_up, seal, step_up_valid, token_digest, totp_step,
)


class Code(StrictSerializer):
    code = serializers.RegexField(r'\A[0-9]{6}\Z', trim_whitespace=False)


class PasswordCode(Code):
    password = serializers.CharField(max_length=1024, trim_whitespace=False)


class Enrollment(StrictSerializer):
    authorization = serializers.RegexField(r'\A[A-Za-z0-9_-]{43}\Z', trim_whitespace=False, required=False)
    password = serializers.CharField(max_length=1024, trim_whitespace=False, required=False)


class RecoveryCode(StrictSerializer):
    code = serializers.RegexField(r'\A[0-9a-f]{24}\Z', trim_whitespace=False)


class PasswordChange(StrictSerializer):
    password = serializers.CharField(max_length=1024, trim_whitespace=False)
    new_password = serializers.CharField(max_length=1024, trim_whitespace=False)


class RecoveryDecision(StrictSerializer):
    identity_verified = serializers.BooleanField()


def validated(serializer, data):
    form = serializer(data=data)
    form.is_valid(raise_exception=True)
    return form.validated_data


def refused(user, action='mfa_verification_denied'):
    audit(user, action, user.pk)
    return Response({'code': 'verification_denied', 'message': 'Verification failed. Check the details and try again.'},
                    status=403)


def limited(request, user, namespace):
    if allow_login(user.email, login_client_address(request.META), namespace=namespace):
        return None
    audit(user, 'mfa_rate_limited', user.pk, flow=namespace)
    return Response({'code': 'rate_limited', 'message': 'Try again later.'}, status=429)


def locked_user(user_id):
    return get_object_or_404(User.objects.select_for_update(), pk=user_id, is_active=True)


def locked_session_user(request):
    user = locked_user(request.user.pk)
    if request.session.get('account_version') != user.session_version:
        raise PermissionDenied('Sign in again to continue.')
    return user


def preauthenticated(request, expected_stage):
    claim = request.session.get(PREAUTH, {})
    now = timezone.now()
    if claim.get('stage') != expected_stage or claim.get('expires', 0) <= int(now.timestamp()):
        raise PermissionDenied('Sign in again to continue.')
    user = locked_user(claim['user'])
    state = AccountSecurity.objects.filter(user=user).first()
    if (claim['version'] != user.session_version
            or not constant_time_compare(claim['auth_hash'], user.get_session_auth_hash())
            or not challenge_matches(state, claim, now)):
        raise PermissionDenied('Sign in again to continue.')
    return user, state, now


def recovery_claim(request, now):
    claim = request.session.get(RECOVERY, {})
    if claim.get('expires', 0) <= int(now.timestamp()):
        raise PermissionDenied('Start account recovery again to continue.')
    identity = get_object_or_404(AccountRecovery.objects.only('user_id', 'reviewer_id'), pk=claim['id'])
    locked = {user.pk: user for user in User.objects.select_for_update()
              .filter(pk__in=(identity.user_id, identity.reviewer_id)).order_by('pk')}
    recovery = get_object_or_404(AccountRecovery, pk=identity.pk)
    user = locked[recovery.user_id]
    reviewer = locked.get(recovery.reviewer_id)
    if (recovery.status != AccountRecovery.Status.APPROVED or recovery.expires_at <= now
            or not user.is_active or user.session_version != recovery.version
            or not current_token(recovery.claimant_digest, recovery.expires_at, claim.get('nonce'), now)
            or not constant_time_compare(claim['auth_hash'], user.get_session_auth_hash())
            or reviewer is None):
        raise PermissionDenied('Current independent recovery approval is required.')
    recovery.reviewer = reviewer
    if not authorization_version(recovery):
        raise PermissionDenied('Current independent recovery approval is required.')
    return user


def setup_factor(request, user, state, now, flow):
    seed = pyotp.random_base32()
    nonce = token_urlsafe(32)
    state.pending_factor = seal(user.pk, seed)
    state.pending_digest = token_digest(nonce)
    state.pending_until = now + CHALLENGE_TTL
    state.save(update_fields=['pending_factor', 'pending_digest', 'pending_until'])
    request.session[PENDING] = {'nonce': nonce, 'user': str(user.pk), 'flow': flow}
    return Response({'setup_key': seed, 'account': user.email})


def verify_factor(request, user, state, code, now, flow):
    pending = request.session.get(PENDING, {})
    if (pending.get('user') != str(user.pk) or pending.get('flow') != flow
            or not current_token(state.pending_digest, state.pending_until, pending.get('nonce'), now)):
        raise PermissionDenied('Start authenticator setup again to continue.')
    step = totp_step(user.pk, state.pending_factor, code, now)
    if step is None:
        return refused(user)
    state.factor = state.pending_factor
    state.last_step = step
    state.restore_pending = False
    clear_authorizations(state)
    codes = issue_recovery_codes(state)
    state.save()
    user.session_version += 1
    user.save(update_fields=['session_version'])
    AccountRecovery.objects.filter(user=user, status__in=('PENDING', 'APPROVED')).update(status='CLOSED')
    audit(user, {'recovery': 'mfa_recovery_completed', 'replacement': 'mfa_replaced'}.get(flow, 'mfa_enrolled'),
          user.pk)
    return Response({'user': UserOutput(user).data, 'recovery_codes': codes,
                     'csrf_token': complete_login(request, user, strong=True)})


@method_decorator(csrf_protect, name='dispatch')
class BeforeLogin(APIView):
    permission_classes = [CredentialWrite]


class Challenge(BeforeLogin):
    @transaction.atomic
    def post(self, request):
        data = validated(Code, request.data)
        user, state, now = preauthenticated(request, 'challenge')
        denial = limited(request, user, 'challenge')
        if denial is not None:
            return denial
        if not consume_totp(state, data['code'], now):
            return refused(user)
        clear_authorizations(state)
        state.save()
        return Response({'user': UserOutput(user).data, 'csrf_token': complete_login(request, user, strong=True)})


class RecoveryStart(BeforeLogin):
    @transaction.atomic
    def post(self, request):
        data = validated(RecoveryCode, request.data)
        user, state, now = preauthenticated(request, 'challenge')
        denial = limited(request, user, 'challenge')
        if denial is not None:
            return denial
        digest = recovery_digest(user.pk, data['code'])
        match = next((stored for stored in state.recovery_digests if constant_time_compare(stored, digest)), None)
        if match is None:
            return refused(user, 'mfa_recovery_denied')
        state.recovery_digests.remove(match)
        clear_authorizations(state)
        state.save()
        AccountRecovery.objects.filter(user=user, status__in=('PENDING', 'APPROVED')).update(status='CLOSED')
        nonce = token_urlsafe(32)
        recovery = AccountRecovery.objects.create(user=user, version=user.session_version,
            claimant_digest=token_digest(nonce), expires_at=now + RECOVERY_TTL)
        request.session.flush()
        request.session[RECOVERY] = {'id': str(recovery.pk), 'nonce': nonce,
            'expires': int(recovery.expires_at.timestamp()), 'auth_hash': user.get_session_auth_hash()}
        rotate_token(request)
        audit(user, 'mfa_recovery_requested', user.pk)
        return Response({'stage': 'recovery_pending', 'csrf_token': get_token(request)}, status=202)


class Factor(BeforeLogin):
    def context(self, request):
        now = timezone.now()
        if settings.MFA_MODE == 'off':
            raise PermissionDenied('Authenticator setup is disabled.')
        if request.session.get(RECOVERY):
            user = recovery_claim(request, now)
            state = get_object_or_404(AccountSecurity, user=user)
            return user, state, now, 'recovery'
        if not request.user.is_authenticated:
            user, state, now = preauthenticated(request, 'enrollment')
            return user, state, now, 'enrollment'
        user = locked_session_user(request)
        state, _ = AccountSecurity.objects.get_or_create(user=user)
        if state.factor:
            require_step_up(request)
            return user, state, now, 'replacement'
        if settings.MFA_MODE != 'enroll':
            raise PermissionDenied('An administrator must authorize authenticator setup.')
        return user, state, now, 'enrollment'

    @transaction.atomic
    def post(self, request):
        data = validated(Enrollment, request.data)
        user, state, now, flow = self.context(request)
        if flow == 'enrollment':
            denial = limited(request, user, 'enrollment')
            if denial is not None:
                return denial
            verified = (user.check_password(data.get('password', '')) if request.user.is_authenticated else
                        current_token(state.enrollment_digest, state.enrollment_until, data.get('authorization'), now))
            if not verified:
                return refused(user, 'mfa_enrollment_denied')
        return setup_factor(request, user, state, now, flow)

    @transaction.atomic
    def put(self, request):
        data = validated(Code, request.data)
        user, state, now, flow = self.context(request)
        denial = limited(request, user, 'enrollment')
        if denial is not None:
            return denial
        if flow == 'enrollment' and not request.user.is_authenticated:
            if not state.enrollment_until or state.enrollment_until <= now:
                raise PermissionDenied('Enrollment approval expired.')
        return verify_factor(request, user, state, data['code'], now, flow)


class StepUp(APIView):
    @transaction.atomic
    def post(self, request):
        data = validated(PasswordCode, request.data)
        user = locked_session_user(request)
        denial = limited(request, user, 'step_up')
        if denial is not None:
            return denial
        if (request.session.get('security_level') != 'mfa' or not user.check_password(data['password'])
                or not consume_totp(AccountSecurity.objects.filter(user=user).first(), data['code'], timezone.now())):
            return refused(user, 'step_up_denied')
        request.session.cycle_key()
        request.session['security_step_up'] = int(timezone.now().timestamp())
        rotate_token(request)
        audit(user, 'step_up_verified', user.pk)
        return Response({'csrf_token': get_token(request)})


class RecoveryCodes(APIView):
    @transaction.atomic
    def post(self, request):
        validated(StrictSerializer, request.data)
        user = locked_session_user(request)
        state = get_object_or_404(AccountSecurity, user=user)
        if not state.factor or state.restore_pending:
            raise PermissionDenied()
        require_step_up(request)
        codes = issue_recovery_codes(state)
        state.save(update_fields=['recovery_digests'])
        AccountRecovery.objects.filter(user=user, status__in=('PENDING', 'APPROVED')).update(status='CLOSED')
        audit(user, 'mfa_recovery_codes_changed', user.pk)
        return Response({'recovery_codes': codes})


class Password(APIView):
    @transaction.atomic
    def post(self, request):
        data = validated(PasswordChange, request.data)
        user = locked_session_user(request)
        if request.session.get('security_level') == 'mfa' or (settings.MFA_MODE == 'enforced' and privileged(user)):
            require_step_up(request)
        denial = limited(request, user, 'password_change')
        if denial is not None:
            return denial
        if not user.check_password(data['password']):
            return refused(user, 'password_change_denied')
        try:
            validate_password(data['new_password'], user)
        except ValidationError as exc:
            raise serializers.ValidationError({'new_password': exc.messages}) from exc
        if user.check_password(data['new_password']):
            raise serializers.ValidationError({'new_password': 'Choose a different password.'})
        user.set_password(data['new_password'])
        user.session_version += 1
        user.save(update_fields=['password', 'session_version'])
        state = AccountSecurity.objects.filter(user=user).first()
        if state is not None:
            clear_authorizations(state)
            state.save()
        AccountRecovery.objects.filter(user=user, status__in=('PENDING', 'APPROVED')).update(status='CLOSED')
        update_session_auth_hash(request, user)
        request.session['account_version'] = user.session_version
        request.session.pop('security_step_up', None)
        rotate_token(request)
        audit(user, 'password_changed', user.pk)
        return Response({'csrf_token': get_token(request)})


def check_reviewer(request, user):
    if not user.has_perm('accounts.manage_accounts') or not step_up_valid(request):
        raise PermissionDenied()


class RecoveryReview(APIView):
    def get(self, request):
        check_reviewer(request, request.user)
        rows = AccountRecovery.objects.filter(status='PENDING', expires_at__gt=timezone.now(),
            user__is_active=True, user__session_version=F('version')
        ).exclude(user=request.user).select_related('user').order_by('created_at')[:100]
        return Response([{'id': str(row.pk), 'email': row.user.email,
                          'expires_at': row.expires_at.isoformat()} for row in rows])


class RecoveryApproval(APIView):
    @transaction.atomic
    def post(self, request, pk):
        check_reviewer(request, request.user)
        if not validated(RecoveryDecision, request.data)['identity_verified']:
            raise serializers.ValidationError({'identity_verified': 'Verify the requester’s identity first.'})
        target_id = get_object_or_404(AccountRecovery.objects.only('user_id'), pk=pk).user_id
        locked = {user.pk: user for user in User.objects.select_for_update()
                  .filter(pk__in=(target_id, request.user.pk)).order_by('pk')}
        reviewer, target = locked[request.user.pk], locked[target_id]
        if (reviewer.pk == target.pk or not reviewer.is_active
                or request.session.get('account_version') != reviewer.session_version):
            raise PermissionDenied()
        check_reviewer(request, reviewer)
        recovery = get_object_or_404(AccountRecovery, pk=pk)
        if (recovery.status != AccountRecovery.Status.PENDING or recovery.expires_at <= timezone.now()
                or not target.is_active or target.session_version != recovery.version):
            return Response({'code': 'stale_recovery', 'message': 'This recovery request is no longer pending.'},
                            status=409)
        recovery.status = AccountRecovery.Status.APPROVED
        recovery.reviewer, recovery.reviewer_version = reviewer, reviewer.session_version
        recovery.save(update_fields=['status', 'reviewer', 'reviewer_version'])
        audit(reviewer, 'mfa_recovery_approved', target.pk)
        return Response(status=204)


class EnrollmentAuthorization(APIView):
    @transaction.atomic
    def post(self, request, pk):
        validated(StrictSerializer, request.data)
        if settings.MFA_MODE == 'off' or request.user.pk == pk:
            raise PermissionDenied()
        locked = {user.pk: user for user in User.objects.select_for_update()
                  .filter(pk__in=(pk, request.user.pk)).order_by('pk')}
        actor = locked[request.user.pk]
        if (not actor.is_active or not actor.has_perm('accounts.manage_accounts')
                or request.session.get('account_version') != actor.session_version or not step_up_valid(request)):
            raise PermissionDenied()
        user = locked.get(pk)
        if user is None or not user.is_active or user.is_superuser:
            raise PermissionDenied()
        state, _ = AccountSecurity.objects.get_or_create(user=user)
        if state.factor or state.restore_pending:
            return Response({'code': 'already_enrolled', 'message': 'Use account recovery for an enrolled account.'},
                            status=409)
        return Response({'authorization': authorize_enrollment(user, state, actor),
                         'expires_at': state.enrollment_until.isoformat()})


class Notices(APIView):
    def get(self, request):
        rows = AuditEvent.objects.filter(target_id=request.user.pk, action__in=NOTICES)[:25]
        return Response(AuditOutput(rows, many=True).data)
