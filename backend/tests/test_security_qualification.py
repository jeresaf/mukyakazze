"""Cross-module security contracts for the staff-only administration API."""
from datetime import timedelta
import re
from uuid import UUID

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.db import DatabaseError, transaction
from django.test import Client
from django.urls import get_resolver
from django.utils import timezone

from accounts.models import AuditEvent
from accounts.services import allow_login
from config.security import validate_allowed_hosts
from events.models import Verification
from test_editorial import staff, occurrences  # shared synthetic fixtures/helpers

pytestmark = pytest.mark.django_db
BASE = '/api/v1/admin/'
PERIOD = '?from=2026-12-10&to=2026-12-16'
UNKNOWN = str(UUID(int=0))
ROUTE_SAMPLES = {'uuid': UNKNOWN, 'str': 'magazine.pdf'}


def assert_no_store(response):
    assert 'no-store' in response['Cache-Control'].split(', ')


def test_anonymous_admin_route_inventory():
    client = Client(enforce_csrf_checks=True)
    paths = [str(p.pattern) for p in get_resolver().url_patterns]
    paths = [p for p in paths if p.startswith(BASE.lstrip('/'))]
    assert len(paths) >= 30
    for path in paths:
        if path.endswith(('auth/session/', 'auth/login/')):
            continue
        concrete = re.sub(r'<(\w+):\w+>', lambda match: ROUTE_SAMPLES[match[1]], path)
        assert '<' not in concrete, path
        response = client.get('/' + concrete)
        assert response.status_code == 403, (path, response.status_code)
        assert_no_store(response)
    session = client.get(BASE+'auth/session/')
    assert session.json()['user'] is None
    assert_no_store(session)


@pytest.mark.parametrize('role', ['Administrator', 'Editor', 'Collector', 'Verifier', 'Publisher'])
def test_role_read_boundaries(role):
    client, _, _ = staff(role)
    admin = role == 'Administrator'
    manager = role in ('Administrator', 'Editor')
    event_staff = role != 'Publisher'
    rules = {
        'users/': admin, 'roles/': admin, 'audit/': admin,
        'events/': event_staff, 'events/statistics/': event_staff,
        'events/assignment-choices/?role=collector': manager,
        'events/workbook/export/': manager, 'issues/': manager,
        'reports/'+PERIOD: manager, 'reports/export/'+PERIOD: manager,
        **{path+'/': True for path in ('categories', 'countries', 'cities', 'areas', 'venues', 'promoters', 'sponsors', 'media')},
    }
    for path, allowed in rules.items():
        response = client.get(BASE+path)
        assert response.status_code == (200 if allowed else 403), (role, path, response.status_code)
        assert_no_store(response)


def test_csrf_and_logout_cache_policy():
    client, token, user = staff('Administrator')
    assert client.get(BASE+'auth/session/').json()['user']['id'] == str(user.pk)
    for path in ('auth/logout/', 'users/', 'events/', 'issues/'):
        response = client.post(BASE+path, {}, content_type='application/json')
        assert response.status_code == 403, path
        assert_no_store(response)
    response = client.post(BASE+'auth/logout/', HTTP_X_CSRFTOKEN=token)
    assert response.status_code == 204
    assert_no_store(response)
    assert client.get(BASE+'auth/session/').json()['user'] is None


@pytest.mark.parametrize('operation', ['update', 'delete'])
def test_database_history_is_append_only(operation, occurrences):
    row = occurrences[0]
    actor = row.event.created_by
    audit = AuditEvent.objects.create(actor=actor, action='synthetic_test', target_id=row.pk)
    decision = Verification.objects.create(occurrence=row, actor=actor, action='submit', reason='Synthetic', version=2)
    for model, record in ((AuditEvent, audit), (Verification, decision)):
        queryset = model.objects.filter(pk=record.pk)
        with pytest.raises(DatabaseError, match='append-only'), transaction.atomic():
            if operation == 'update':
                queryset.update(created_at=timezone.now())
            else:
                queryset.delete()
        assert queryset.exists()


@pytest.mark.parametrize('debug,hosts,allowed', [
    (False, [], False), (False, ['*'], False),
    (False, ['admin.example.test'], True), (True, ['*'], True),
])
def test_production_host_policy(debug, hosts, allowed):
    if allowed:
        validate_allowed_hosts(debug, hosts)
    else:
        with pytest.raises(ImproperlyConfigured):
            validate_allowed_hosts(debug, hosts)


def test_login_address_limit_spans_multiple_accounts():
    for i in range(40):
        assert allow_login(f'synthetic-{i}@example.test', '192.0.2.10')
    assert not allow_login('another@example.test', '192.0.2.10')
    assert allow_login('different@example.test', '192.0.2.11')


def test_login_bucket_expires(monkeypatch):
    start = timezone.now()
    for _ in range(10):
        assert allow_login('synthetic@example.test', '192.0.2.10')
    assert not allow_login('synthetic@example.test', '192.0.2.10')
    monkeypatch.setattr(timezone, 'now', lambda: start+timedelta(minutes=16))
    assert allow_login('synthetic@example.test', '192.0.2.10')


def test_login_responses_not_cacheable():
    from test_editorial import PASSWORD
    _, _, user = staff('Collector')
    client = Client(enforce_csrf_checks=True)
    token = client.get(BASE+'auth/session/').json()['csrf_token']
    for password, expected in (('incorrect', 403), (PASSWORD, 200)):
        response = client.post(BASE+'auth/login/', {'email':user.email,'password':password},
                               content_type='application/json', HTTP_X_CSRFTOKEN=token)
        assert response.status_code == expected
        assert_no_store(response)
