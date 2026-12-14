"""FR-10: independent PostgreSQL sessions, synthetic identities only."""
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from django.contrib.auth.models import Group, Permission
from django.db import OperationalError, connection, connections, transaction

from accounts.models import User
from publishing import magazine, service
from publishing.models import Decision, MagazineDecision, MagazineOutbox, Outbox, Stream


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
