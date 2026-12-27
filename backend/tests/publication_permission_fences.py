"""FR-10: independent PostgreSQL sessions, synthetic identities only."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from django.contrib.auth.models import Group, Permission
from django.contrib.sessions.models import Session
from django.core.exceptions import PermissionDenied
from django.db import OperationalError, connection, connections, transaction
from django.test import Client
from django.utils import timezone

from accounts.models import User
from accounts.strong_auth import STEP_UP_SECONDS
from catalog.models import Category
from editorial.models import Issue
from publishing import magazine, service
from publishing.models import Decision, MagazineDecision, MagazineOutbox, MagazineStream, Outbox, Stream


def publish_during_change(command):
    # Both commands must fail at the source fence, before reading session or payload.
    try:
        with pytest.raises(OperationalError) as denied:
            command(None, uuid4(), {})
        assert denied.value.__cause__.sqlstate == '55P03'  # lock_not_available
    finally:
        connections.close_all()


@pytest.fixture(scope='module', params=[False, True], ids=['direct', 'group'])
def granted_actor(request, django_db_setup, django_db_blocker):
    # Commit setup before the per-test transaction, so the setup writes
    # themselves cannot cause a false positive on the source table locks.
    via_group = request.param
    with django_db_blocker.unblock():
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_database()")
            assert cursor.fetchone()[0].startswith('test_phase09c_')
        actor = User.objects.create_user(f'fence-{via_group}@example.test')
        group = Group.objects.create(name=f'Synthetic publication approvers {via_group}')
        actor.groups.add(group)
        grants = group.permissions if via_group else actor.user_permissions
        permissions = list(Permission.objects.filter(
            content_type__app_label='publishing',
            codename__in=['authorize_event', 'authorize_public_magazine'],
        ))
        assert len(permissions) == 2
        grants.add(*permissions)
        return actor, grants, permissions


def check_uncontested_fence():
    try:
        with transaction.atomic():
            service.lock_sources()
    finally:
        connections.close_all()


@pytest.mark.django_db
def test_inflight_revocation_fences_both_streams_and_rollback_restores_epoch(granted_actor):
    actor, grants, permissions = granted_actor

    def epoch():
        return Stream.objects.get(pk=1).permission_epoch

    def allowed():
        fresh = User.objects.get(pk=actor.pk)
        return [service.has(fresh, permission) for permission in (service.AUTHORIZE, magazine.AUTHORIZE)]

    before = epoch()
    assert allowed() == [True, True]
    with ThreadPoolExecutor(max_workers=1) as pool, transaction.atomic():
        pool.submit(check_uncontested_fence).result(timeout=10)
        grants.remove(*permissions)
        assert epoch() > before
        assert allowed() == [False, False]
        for command in (service.command, magazine.command):
            pool.submit(publish_during_change, command).result(timeout=10)
        transaction.set_rollback(True)
    assert epoch() == before
    assert allowed() == [True, True]
    grants.remove(*permissions)
    revoked = epoch()
    assert revoked > before
    assert allowed() == [False, False]
    grants.add(*permissions)
    assert epoch() > revoked
    assert allowed() == [True, True]
    for model in (Decision, MagazineDecision, Outbox, MagazineOutbox):
        assert not model.objects.exists()


@pytest.fixture(scope='module')
def publication_client(granted_actor, django_db_blocker):
    actor, _, _ = granted_actor
    with django_db_blocker.unblock():
        # Commit the session and issue before competing connections attempt
        # publication. Seed step-up state only in the guarded disposable DB.
        start = date(2026, 12, 10) + timedelta(days=7 * Issue.objects.count())
        issue = Issue.objects.create(number=Issue.objects.count() + 1, week_start=start,
                                     grid_day=start + timedelta(days=1), created_by=actor)
        client = Client(enforce_csrf_checks=True)
        client.force_login(actor)
        session = client.session
        session.update({
            'account_version': actor.session_version,
            'security_level': 'mfa',
            'security_step_up': int(timezone.now().timestamp()),
        })
        session.save()
        token = client.get('/api/v1/admin/auth/session/').json()['csrf_token']
        return client, token, issue.pk


def post_approval(client, token, url, payload):
    try:
        response = client.post(url, payload, content_type='application/json', HTTP_X_CSRFTOKEN=token)
        return response.status_code, response.json()
    finally:
        connections.close_all()


@pytest.mark.django_db
@pytest.mark.parametrize('writer', ['revocation', 'membership', 'category', 'issue'])
def test_authenticated_approval_during_source_change(granted_actor, publication_client, writer):
    actor, grants, permissions = granted_actor
    client, token, issue_id = publication_client
    # Nonexistent revisions let us distinguish a successful authorization
    # followed by a source conflict from a permission or locking failure.
    event = {'action': 'approve', 'reason': 'Synthetic review', 'revision': str(uuid4()),
             'request_id': str(uuid4())}
    edition = {**event, 'request_id': str(uuid4()), 'snapshot_digest': 'a' * 64}
    endpoints = [
        (f'/api/v1/admin/public-events/{uuid4()}/', event,
         'A current verified occurrence and active catalog are required.'),
        (f'/api/v1/admin/issues/{issue_id}/public-magazine/', edition,
         'Select a revision belonging to this issue.'),
    ]
    with ThreadPoolExecutor(max_workers=1) as pool:
        def check_status(event_status, magazine_status):
            for (url, payload, conflict), expected in zip(endpoints, (event_status, magazine_status), strict=True):
                status, body = pool.submit(post_approval, client, token, url, payload).result(timeout=10)
                assert status == expected, body
                if status == 409:
                    assert body['message'] == conflict
                elif status == 503:
                    assert 'inputs are busy' in body['message']

        def streams():
            return [model.objects.values().get(pk=1) for model in (Stream, MagazineStream)]

        before = streams()
        original = Issue.objects.get(pk=issue_id).feature_title
        check_status(409, 409)
        with transaction.atomic():
            if writer == 'revocation':
                grants.remove(*permissions)
                check_status(503, 503)
                # The writer's own transaction already sees the removed grants.
                for url, payload, _ in endpoints:
                    denied = client.post(url, payload, content_type='application/json', HTTP_X_CSRFTOKEN=token)
                    assert denied.status_code == 403, denied.content
            elif writer == 'membership':
                group = actor.groups.get()
                inherited = group.permissions.filter(pk=permissions[0].pk).exists()
                actor.groups.remove(group)
                assert streams()[0]['permission_epoch'] > before[0]['permission_epoch']
                check_status(503, 503)
                # Direct grants survive removal from an unrelated group.
                for url, payload, conflict in endpoints:
                    response = client.post(url, payload, content_type='application/json', HTTP_X_CSRFTOKEN=token)
                    assert response.status_code == (403 if inherited else 409), response.content
                    if not inherited:
                        assert response.json()['message'] == conflict
            elif writer == 'category':
                category = Category.objects.create(code='FENCE', label='Synthetic category', colour='#123456')
                assert streams()[0]['source_epoch'] > before[0]['source_epoch']
                check_status(503, 503)
            else:
                # Magazine-only edits must not take the independent event endpoint offline.
                assert Issue.objects.filter(pk=issue_id).update(feature_title='Pending edit') == 1
                check_status(409, 503)
            transaction.set_rollback(True)
        assert Issue.objects.get(pk=issue_id).feature_title == original
        if writer == 'category':
            assert not Category.objects.filter(pk=category.pk).exists()
        check_status(409, 409)
        assert streams() == before
    for model in (Decision, MagazineDecision, Outbox, MagazineOutbox):
        assert not model.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize('change', [
    'revoked', 'replaced', 'expired_step_up', 'downgraded', 'missing_level',
    'noninteger_step_up', 'noninteger_version', 'invalid_hash', 'missing_hash', 'changed_backend',
    'other_configured_backend', 'password_rotated',
])
def test_approval_rechecks_session_after_request_authentication(granted_actor, publication_client, change, settings):
    actor, _, _ = granted_actor
    client, _, issue_id = publication_client
    cached = client.session
    assert cached['security_level'] == 'mfa'  # Force the request-side read before the change.
    request = SimpleNamespace(user=actor, session=cached)
    assert service.current_actor(request, service.AUTHORIZE) == actor
    assert service.current_actor(request, magazine.AUTHORIZE) == actor
    if change == 'revoked':
        Session.objects.get(session_key=cached.session_key).delete()
    elif change == 'password_rotated':
        # Isolate the Django password binding from account-version changes.
        User.objects.filter(pk=actor.pk).update(password='!rotated-synthetic-credential')
    else:
        persisted = client.session
        if change == 'invalid_hash':
            persisted['_auth_user_hash'] = '0' * 64
        elif change == 'missing_hash':
            del persisted['_auth_user_hash']
        elif change == 'other_configured_backend':
            other = 'django.contrib.auth.backends.AllowAllUsersModelBackend'
            settings.AUTHENTICATION_BACKENDS = [*settings.AUTHENTICATION_BACKENDS, other]
            persisted['_auth_user_backend'] = other
        elif change == 'changed_backend':
            persisted['_auth_user_backend'] = 'unconfigured.backend'
        elif change == 'downgraded':
            persisted['security_level'] = 'password'
        elif change == 'missing_level':
            del persisted['security_level']
        elif change == 'noninteger_step_up':
            persisted['security_step_up'] = float(cached['security_step_up'])
        elif change == 'noninteger_version':
            persisted['account_version'] = float(cached['account_version'])
        elif change == 'replaced':
            persisted['security_step_up'] -= 1
        else:
            stale = int(timezone.now().timestamp()) - STEP_UP_SECONDS - 1
            cached['security_step_up'] = persisted['security_step_up'] = stale
        persisted.save()
    for command, subject in ((service.command, uuid4()), (magazine.command, issue_id)):
        with pytest.raises(PermissionDenied) as denied:
            command(request, subject, {'action': 'approve', 'request_id': uuid4(),
                                       'revision': uuid4(), 'reason': 'Expired authority',
                                       'snapshot_digest': 'a' * 64})
        expected = 'fresh multi-factor' if change in ('revoked', 'expired_step_up') else 'session changed'
        assert expected in str(denied.value)
    for model in (Decision, MagazineDecision, Outbox, MagazineOutbox):
        assert not model.objects.exists()


@pytest.mark.django_db
def test_clock_change_between_authentication_and_approval(granted_actor, publication_client, monkeypatch):
    actor, _, _ = granted_actor
    client, _, issue_id = publication_client
    request = SimpleNamespace(user=actor, session=client.session)
    now = timezone.now()
    verified = now + timedelta(seconds=request.session['security_step_up'] - int(now.timestamp()))
    for elapsed in (0, STEP_UP_SECONDS, STEP_UP_SECONDS + 1, -1):
        instant = verified + timedelta(seconds=elapsed)
        monkeypatch.setattr(timezone, 'now', lambda: instant)
        for command, subject, permission in (
            (service.command, uuid4(), service.AUTHORIZE),
            (magazine.command, issue_id, magazine.AUTHORIZE),
        ):
            if elapsed in (0, STEP_UP_SECONDS):
                assert service.current_actor(request, permission) == actor
                continue
            with pytest.raises(PermissionDenied, match='fresh multi-factor'):
                command(request, subject, {'action': 'approve', 'request_id': uuid4(),
                                           'revision': uuid4(), 'reason': 'Clock changed',
                                           'snapshot_digest': 'a' * 64})
    for model in (Decision, MagazineDecision, Outbox, MagazineOutbox):
        assert not model.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize('revoked', [service.AUTHORIZE, magazine.AUTHORIZE])
def test_partial_revocation_after_permission_cache_fill(granted_actor, publication_client, revoked):
    actor, grants, permissions = granted_actor
    client, _, issue_id = publication_client
    request = SimpleNamespace(user=User.objects.get(pk=actor.pk), session=client.session)
    targets = {
        service.AUTHORIZE: (service.command, uuid4()),
        magazine.AUTHORIZE: (magazine.command, issue_id),
    }
    for permission in targets:
        assert request.user.has_perm(permission)
        assert service.current_actor(request, permission) == actor
    retained = next(name for name in targets if name != revoked)
    with transaction.atomic():
        grants.remove(next(p for p in permissions if p.codename == revoked.split('.')[1]))
        # The request's cached grant must never authorize a publication.
        assert request.user.has_perm(revoked)
        command, subject = targets[revoked]
        with pytest.raises(PermissionDenied, match='Current publication permission'):
            command(request, subject, {'action': 'approve', 'request_id': uuid4(),
                                       'revision': uuid4(), 'reason': 'Partial revocation',
                                       'snapshot_digest': 'a' * 64})
        assert service.current_actor(request, retained) == actor
        transaction.set_rollback(True)
    for permission in targets:
        assert service.current_actor(request, permission) == actor
    for model in (Decision, MagazineDecision, Outbox, MagazineOutbox):
        assert not model.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize('permission', [service.AUTHORIZE, magazine.AUTHORIZE])
def test_session_expires_while_acquiring_publication_lock(
        granted_actor, publication_client, monkeypatch, permission):
    actor, _, _ = granted_actor
    client, _, _ = publication_client
    request = SimpleNamespace(user=actor, session=client.session)
    before = timezone.now()
    expiry = before + timedelta(seconds=1)
    Session.objects.filter(session_key=request.session.session_key).update(expire_date=expiry)
    monkeypatch.setattr(timezone, 'now', lambda: before)
    assert service.current_actor(request, permission) == actor

    original = Session.from_db

    def after_lock(*args, **kwargs):
        session = original(*args, **kwargs)
        monkeypatch.setattr(timezone, 'now', lambda: expiry)
        return session

    monkeypatch.setattr(Session, 'from_db', staticmethod(after_lock))
    with pytest.raises(PermissionDenied, match='fresh multi-factor'):
        service.current_actor(request, permission)


@pytest.mark.django_db
@pytest.mark.parametrize('deadline', ['session', 'step_up'])
def test_expiry_after_outbox_write_rolls_back_publication(
        granted_actor, publication_client, monkeypatch, deadline):
    actor, grants, _ = granted_actor
    grants.add(Permission.objects.get(content_type__app_label='publishing',
                                      codename='suspend_public_magazine'))
    client, _, issue_id = publication_client
    request = SimpleNamespace(user=actor, session=client.session)
    before = timezone.now()
    if deadline == 'session':
        Session.objects.filter(session_key=request.session.session_key).update(
            expire_date=before + timedelta(seconds=1))
    elapsed = 1 if deadline == 'session' else STEP_UP_SECONDS + 1
    monkeypatch.setattr(timezone, 'now', lambda: before)
    initial = MagazineStream.objects.values().get(pk=1)
    original = magazine.append
    written = []

    def delayed_append(stream, operation):
        original(stream, operation)
        written.append(stream.sequence)
        monkeypatch.setattr(timezone, 'now', lambda: before + timedelta(seconds=elapsed))

    monkeypatch.setattr(magazine, 'append', delayed_append)
    values = {'action': 'suspend', 'reason': 'Synthetic suspension', 'request_id': uuid4()}
    with pytest.raises(PermissionDenied, match='fresh multi-factor'):
        magazine.command(request, issue_id, values)
    assert written == [initial['sequence'] + 1]
    assert MagazineStream.objects.values().get(pk=1) == initial
    assert not MagazineOutbox.objects.filter(sequence=written[0]).exists()
    assert not MagazineDecision.objects.filter(request_id=values['request_id']).exists()
