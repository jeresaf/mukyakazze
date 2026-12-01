from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pyotp
import pytest
from cryptography.fernet import Fernet
from django.conf import global_settings
from django.contrib.auth.hashers import identify_hasher
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection, connections
from django.db.migrations.executor import MigrationExecutor
from django.test import Client, override_settings
from django.utils import timezone

from accounts.models import AccountRecovery, AccountSecurity, AuditEvent, User
from accounts.services import provision_roles
from accounts.strong_auth import authorize_enrollment, quarantine_restored_security, seal

BASE = '/api/v1/admin/'
PASSWORD = 'Account-security-test-only-49!'
pytestmark = pytest.mark.django_db


class Browser:
    def __init__(self):
        self.client = Client(enforce_csrf_checks=True)
        self.token = ''
        self.session()

    def session(self):
        data = self.client.get(BASE + 'auth/session/').json()
        self.token = data['csrf_token']
        return data

    def write(self, path, data=None, method='post'):
        result = getattr(self.client, method)(BASE + path, data or {}, content_type='application/json',
                                               HTTP_X_CSRFTOKEN=self.token)
        if result.status_code != 204 and result.json().get('csrf_token'):
            self.token = result.json()['csrf_token']
        return result

    def login(self, user, password=PASSWORD):
        return self.write('auth/login/', {'email': user.email, 'password': password})


@pytest.fixture
def clock(settings, monkeypatch):
    settings.MFA_MODE = 'enforced'
    settings.MFA_KEYS = (Fernet.generate_key(),)
    now = timezone.now().replace(microsecond=0)
    clock = [now]
    monkeypatch.setattr(timezone, 'now', lambda: clock[0])

    def advance(seconds=30):
        clock[0] += timedelta(seconds=seconds)

    return advance


@pytest.fixture
def users():
    provision_roles()
    group = Group.objects.get(name='Administrator')
    users = [User.objects.create_user(f'{index}@example.test', PASSWORD) for index in range(2)]
    for user in users:
        user.groups.add(group)
    return users


def current_code(seed):
    return pyotp.TOTP(seed).at(int(timezone.now().timestamp()))


def enroll(browser, user):
    state, _ = AccountSecurity.objects.get_or_create(user=user)
    authorization = authorize_enrollment(user, state)
    assert browser.login(user).json()['stage'] == 'enrollment'
    setup = browser.write('auth/factor/', {'authorization': authorization})
    assert setup.status_code == 200, setup.content
    seed = setup.json()['setup_key']
    confirmed = browser.write('auth/factor/', {'code': current_code(seed)}, method='put')
    assert confirmed.status_code == 200, confirmed.content
    return seed, confirmed.json()['recovery_codes']


def step_up(browser, seed, clock):
    clock()
    result = browser.write('auth/step-up/', {'password': PASSWORD, 'code': current_code(seed)})
    assert result.status_code == 200, result.content
    assert browser.session()['security']['step_up']


def test_enforced_enrollment_and_otp_replay(clock, users):
    user = users[0]
    browser = Browser()
    assert browser.login(user).status_code == 403
    # A password session created before enforcement loses its privileged access.
    with override_settings(MFA_MODE='off'):
        assert browser.login(user).status_code == 200
    assert browser.session()['user'] is None
    seed, codes = enroll(browser, user)
    state = AccountSecurity.objects.get(user=user)
    assert len(codes) == len(set(codes)) == 8
    assert seed.encode() not in bytes(state.factor)
    assert not set(codes).intersection(state.recovery_digests)
    assert not state.enrollment_digest and not state.pending_factor

    browser.write('auth/logout/')
    assert browser.login(user).json()['stage'] == 'challenge'
    assert browser.session()['user'] is None
    assert browser.client.get(BASE + 'users/').status_code == 403
    code = current_code(seed)
    assert browser.client.post(BASE + 'auth/challenge/', {'code': code}).status_code == 403
    assert browser.write('auth/challenge/', {'code': code}).status_code == 403
    clock()
    assert browser.write('auth/challenge/', {'code': current_code(seed)}).status_code == 200
    assert browser.session()['security']['strong']
    assert not browser.session()['security']['step_up']


def test_step_up_expiry_and_enrollment_authorization(clock, users):
    actor, target = users
    browser = Browser()
    seed, _ = enroll(browser, actor)
    path = f'users/{target.pk}/enrollment/'
    assert browser.write(path).status_code == 403
    step_up(browser, seed, clock)
    result = browser.write(path)
    assert result.status_code == 200, result.content
    authorization = result.json()['authorization']
    claimant = Browser()
    assert claimant.login(target).status_code == 202
    assert claimant.write('auth/factor/', {'authorization': 'x' * 43}).status_code == 403
    assert claimant.write('auth/factor/', {'authorization': authorization}).status_code == 200
    clock(301)
    assert claimant.write('auth/factor/', {'code': '123456'}, method='put').status_code == 403
    assert browser.write(path).status_code == 403


def test_recovery_requires_an_independent_verified_reviewer(clock, users):
    target, reviewer = users
    existing, supervisor = Browser(), Browser()
    seed, codes = enroll(existing, target)
    reviewer_seed, _ = enroll(supervisor, reviewer)
    claimant = Browser()
    assert claimant.login(target).status_code == 202
    assert claimant.write('auth/recovery/', {'code': codes[0]}).status_code == 202
    assert claimant.session()['security']['stage'] == 'recovery_pending'
    assert claimant.write('auth/factor/').status_code == 403
    assert claimant.client.get(BASE + 'users/').status_code == 403
    recovery = AccountRecovery.objects.get(user=target)
    approval_path = f'security/recovery/{recovery.pk}/'
    step_up(existing, seed, clock)
    approval = {'identity_verified': True}
    assert existing.write(approval_path, approval).status_code == 403
    assert supervisor.write(approval_path, approval).status_code == 403
    step_up(supervisor, reviewer_seed, clock)
    assert supervisor.client.get(BASE + 'security/recovery/').json()[0]['id'] == str(recovery.pk)
    assert supervisor.write(approval_path, {'identity_verified': False}).status_code == 400
    assert supervisor.write(approval_path, approval).status_code == 204
    assert claimant.session()['security']['stage'] == 'recovery_approved'
    setup = claimant.write('auth/factor/').json()['setup_key']
    done = claimant.write('auth/factor/', {'code': current_code(setup)}, method='put')
    assert done.status_code == 200, done.content
    assert existing.session()['user'] is None
    assert claimant.session()['security']['strong']
    assert codes[0] not in done.json()['recovery_codes']
    recovery.refresh_from_db()
    assert recovery.status == AccountRecovery.Status.CLOSED
    assert AuditEvent.objects.filter(action='mfa_recovery_approved', actor=reviewer, target_id=target.pk).exists()
    assert not AuditEvent.objects.filter(details__contains={'code': codes[0]}).exists()


def test_password_and_factor_changes_fence_old_sessions(clock, users):
    user = users[0]
    browser = Browser()
    seed, _ = enroll(browser, user)
    other = Browser()
    clock()
    assert other.login(user).status_code == 202
    assert other.write('auth/challenge/', {'code': current_code(seed)}).status_code == 200
    step_up(browser, seed, clock)
    password = 'Different-test-only-49!'
    result = browser.write('auth/password/', {'password': PASSWORD, 'new_password': password})
    assert result.status_code == 200, result.content
    assert other.session()['user'] is None
    assert browser.session()['security']['strong']
    assert not browser.session()['security']['step_up']
    assert browser.write('auth/recovery-codes/').status_code == 403
    clock()
    assert browser.write('auth/step-up/', {'password': password, 'code': current_code(seed)}).status_code == 200
    new_seed = browser.write('auth/factor/').json()['setup_key']
    result = browser.write('auth/factor/', {'code': current_code(new_seed)}, method='put')
    assert result.status_code == 200, result.content
    assert browser.session()['security']['strong']
    assert not browser.session()['security']['step_up']


def test_restored_factors_and_recovery_material_are_quarantined(clock, users):
    user = users[0]
    browser = Browser()
    _, codes = enroll(browser, user)
    claimant = Browser()
    assert claimant.login(user).status_code == 202
    assert claimant.write('auth/recovery/', {'code': codes[0]}).status_code == 202
    quarantine_restored_security()
    state = AccountSecurity.objects.get(user=user)
    assert state.restore_pending and state.factor and not state.recovery_digests
    assert AccountRecovery.objects.get(user=user).status == AccountRecovery.Status.CLOSED
    assert claimant.login(user).status_code == 403


def test_active_key_writes_and_previous_key_reads(clock, users, settings):
    user = users[0]
    seed = pyotp.random_base32()
    state = AccountSecurity.objects.create(user=user, factor=seal(user.pk, seed))
    settings.MFA_KEYS = (Fernet.generate_key(), *settings.MFA_KEYS)
    browser = Browser()
    assert browser.login(user).status_code == 202
    assert browser.write('auth/challenge/', {'code': current_code(seed)}).status_code == 200
    state.refresh_from_db()
    assert state.last_step > 0


def test_rotate_mfa_key_preserves_valid_authenticator_and_session(clock, users, settings):
    user = users[0]
    browser = Browser()
    seed, _ = enroll(browser, user)
    old_key = settings.MFA_KEYS[0]
    new_key = Fernet.generate_key()
    settings.MFA_KEYS = (new_key, old_key)
    with pytest.raises(CommandError):
        call_command('rotate_mfa_keys')
    call_command('rotate_mfa_keys', '--apply')
    settings.MFA_KEYS = (new_key,)
    call_command('rotate_mfa_keys')
    assert browser.session()['security']['strong']
    browser.write('auth/logout/')
    assert browser.login(user).json()['stage'] == 'challenge'
    clock()
    assert browser.write('auth/challenge/', {'code': current_code(seed)}).status_code == 200


@override_settings(PASSWORD_HASHERS=global_settings.PASSWORD_HASHERS)
def test_default_password_hasher_and_credential_redaction(clock, caplog):
    provision_roles()
    user = User.objects.create_user('hashing@example.test', PASSWORD)
    user.groups.add(Group.objects.get(name='Administrator'))
    assert identify_hasher(user.password).algorithm == 'pbkdf2_sha256'
    assert user.password != PASSWORD and user.check_password(PASSWORD)
    browser = Browser()
    seed, codes = enroll(browser, user)
    state = AccountSecurity.objects.get(user=user)
    public_reads = [browser.client.get(BASE + route) for route in ('auth/session/', 'auth/notices/', 'audit/')]
    assert all(result.status_code == 200 and 'no-store' in result['Cache-Control'] for result in public_reads)
    visible = repr(list(AuditEvent.objects.values_list('details', flat=True)))
    visible += caplog.text + ''.join(result.content.decode() for result in public_reads)
    for secret in [PASSWORD, seed, *codes]:
        assert secret not in visible
    assert not set(codes).intersection(state.recovery_digests)


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
@pytest.mark.parametrize('flow,expected', [('challenge', 200), ('recovery', 202)])
def test_concurrent_preauth_consumption(clock, users, flow, expected):
    user = users[0]
    setup = Browser()
    seed, recovery_codes = enroll(setup, user)
    original = Browser()
    assert original.login(user).status_code == 202
    clock()
    code = recovery_codes[0] if flow == 'recovery' else current_code(seed)
    barrier = Barrier(2)

    def consume():
        try:
            client = Client(enforce_csrf_checks=True)
            client.cookies.update(original.client.cookies)
            barrier.wait(timeout=10)
            return client.post(BASE + f'auth/{flow}/', {'code': code}, content_type='application/json',
                               HTTP_X_CSRFTOKEN=original.token).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda _: consume(), range(2)))
    assert sorted(outcomes) == [expected, 403]
    retry = Browser()
    assert retry.login(user).status_code == 202
    assert retry.write(f'auth/{flow}/', {'code': code}).status_code == 403
    assert AccountRecovery.objects.filter(user=user).count() == (1 if flow == 'recovery' else 0)


def test_role_change_requires_step_up_and_invalidates_password_session(clock, users):
    admin = Browser()
    seed, _ = enroll(admin, users[0])
    user = User.objects.create_user('promote@example.test', PASSWORD)
    recipient = Browser()
    assert recipient.login(user).status_code == 200
    update = {'expected_version': user.session_version, 'roles': ['Collector']}
    path = f'users/{user.pk}/'
    assert admin.write(path, update, method='patch').json()['code'] == 'step_up_required'
    step_up(admin, seed, clock)
    assert admin.write(path, update, method='patch').status_code == 200
    assert recipient.session()['user'] is None
    assert recipient.login(user).json()['code'] == 'mfa_unavailable'
    assert recipient.client.get(BASE + 'events/').status_code == 403


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_enforced_mfa_upgrade_retains_existing_accounts(clock):
    provision_roles()
    retained = User.objects.create_user('retained@example.test', PASSWORD)
    retained.groups.add(Group.objects.get(name='Administrator'))
    browser = Browser()
    with override_settings(MFA_MODE='off'):
        assert browser.login(retained).status_code == 200
    executor = MigrationExecutor(connection)
    latest = executor.loader.graph.leaf_nodes()
    try:
        executor.migrate([('accounts', '0002_audit_guard')])
        assert 'accounts_accountsecurity' not in connection.introspection.table_names()
        assert User.objects.filter(pk=retained.pk, email=retained.email).exists()
    finally:
        MigrationExecutor(connection).migrate(latest)
    user = User.objects.get(pk=retained.pk)
    assert user.check_password(PASSWORD) and user.has_perm('accounts.manage_accounts')
    assert not AccountSecurity.objects.filter(user=user).exists()
    assert browser.session()['user'] is None
    assert browser.login(user).json()['code'] == 'mfa_unavailable'
    enroll(browser, user)
    assert browser.session()['security']['strong']
