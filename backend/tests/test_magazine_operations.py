from datetime import timedelta
from io import StringIO
import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError
from django.test import RequestFactory
from django.utils import timezone

from accounts.views import live, ready
from config.magazine_operations import MIN_CUSTODY_BYTES, WEB_CUSTODY, validate
from editorial.management.commands import magazine_health
from editorial.models import RenderJob
from editorial.render_jobs import claim_job
from test_editorial import occurrences  # noqa: F401
from test_magazine_compilation import approved  # noqa: F401
from test_render_gateway import IMAGE, RUNNER, storage, submit  # noqa: F401


def production(env=None, *, root='', days=None, capacity=MIN_CUSTODY_BYTES):
    return validate(env or {}, root=root, retention_days=days, capacity_bytes=capacity)


def options(**changes):
    return {'MUK_MAGAZINE_OPERATIONS': 'preview', 'MUK_CUSTODY_RETENTION_DAYS': '30',
            'MUK_CUSTODY_CAPACITY_MIB': '1024', **changes}


def test_production_default_and_explicit_component_boundaries():
    assert production() == ('disabled', 'web')
    assert production(options(), root=WEB_CUSTODY, days=30) == ('preview', 'web')
    dispatcher = options(MUK_MAGAZINE_COMPONENT='dispatcher', MUK_RENDER_RUNNER='fixture', MUK_RENDER_SCRATCH='/var/work')
    assert production(dispatcher, root='/srv/custody', days=30) == ('preview', 'dispatcher')
    assert production(options(MUK_MAGAZINE_COMPONENT='backup'), root='/srv/custody', days=30) == ('preview', 'backup')


@pytest.mark.parametrize('env,root,days,capacity', [
    ({'MUK_MAGAZINE_SIMULATION': '1'}, '', None, MIN_CUSTODY_BYTES),
    ({'MUK_MAGAZINE_SIMULATION': 'true'}, '', None, MIN_CUSTODY_BYTES),
    ({'DOCKER_HOST': 'unix:///fixture.sock'}, '', None, MIN_CUSTODY_BYTES),
    ({'DOCKER_CONTEXT': 'remote'}, '', None, MIN_CUSTODY_BYTES),
    ({}, WEB_CUSTODY, None, MIN_CUSTODY_BYTES),
    (options(), WEB_CUSTODY, None, MIN_CUSTODY_BYTES),
    (options(), '/elsewhere', 30, MIN_CUSTODY_BYTES),
    (options(), WEB_CUSTODY, 30, MIN_CUSTODY_BYTES - 1),
    (options(MUK_RENDER_RUNNER='fixture'), WEB_CUSTODY, 30, MIN_CUSTODY_BYTES),
    (options(MUK_MAGAZINE_COMPONENT='dispatcher', MUK_RENDER_RUNNER='fixture', MUK_RENDER_SCRATCH='/srv/custody/scratch'),
     '/srv/custody', 30, MIN_CUSTODY_BYTES),
    (options(MUK_MAGAZINE_COMPONENT='backup', MUK_RENDER_SCRATCH='/var/work'), '/srv/custody', 30, MIN_CUSTODY_BYTES),
    (options(MUK_MAGAZINE_COMPONENT='backup'), '/srv/custody/../other', 30, MIN_CUSTODY_BYTES),
])
def test_production_rejects_unsafe_or_incomplete_settings(env, root, days, capacity):
    with pytest.raises(ImproperlyConfigured):
        production(env, root=root, days=days, capacity=capacity)


def test_http_probes_hide_details_and_disable_caching():
    request = RequestFactory().get('/health/ready/')
    with patch('accounts.views.connection.cursor', side_effect=DatabaseError('fixture private failure')):
        unavailable = ready(request)
    assert unavailable.status_code == 503 and json.loads(unavailable.content) == {'status': 'unavailable'}
    assert 'no-store' in unavailable['Cache-Control'] and 'private failure' not in str(unavailable.content)
    with patch('accounts.views.connection.cursor') as cursor:
        assert ready(request).status_code == 200
        cursor.return_value.__enter__.return_value.execute.assert_called_once_with('SELECT 1')
    assert 'no-store' in live(request)['Cache-Control']


def test_web_process_cannot_run_dispatcher(settings):
    settings.MAGAZINE_COMPONENT = 'web'
    with pytest.raises(CommandError, match='restricted to the dispatcher'):
        call_command('render_gateway', 'run', '--image-id', IMAGE)
    with pytest.raises(CommandError, match='dedicated operator'):
        call_command('artifact_custody', 'reconcile')


def test_disabled_health_is_read_only_and_reports_docker_access(settings, monkeypatch):
    settings.MAGAZINE_OPERATIONS = 'disabled'
    settings.MAGAZINE_COMPONENT = 'web'
    monkeypatch.setattr(magazine_health, 'web_docker_unavailable', lambda: True)
    out = StringIO()
    call_command('magazine_health', stdout=out)
    assert json.loads(out.getvalue()) == {'status':'disabled', 'mode':'disabled', 'component':'web', 'problems':[]}
    monkeypatch.setattr(magazine_health, 'web_docker_unavailable', lambda: False)
    out = StringIO()
    with pytest.raises(CommandError):
        call_command('magazine_health', stdout=out)
    assert json.loads(out.getvalue())['problems'] == ['web_docker_access']


@pytest.mark.django_db
def test_local_probe_counts_real_jobs_and_only_aggregated_custody(approved, storage, settings, monkeypatch):
    settings.MAGAZINE_COMPONENT = 'web'
    settings.MAGAZINE_OPERATIONS = 'preview'
    monkeypatch.setattr(magazine_health, 'read_only_mount', lambda root: True)
    monkeypatch.setattr(magazine_health, 'web_docker_unavailable', lambda: True)
    monkeypatch.setattr(magazine_health.os, 'statvfs',
        lambda root: SimpleNamespace(f_bavail=1024**2, f_blocks=2*1024**2, f_frsize=4096))
    _, job = submit(approved)
    out = StringIO()
    call_command('magazine_health', '--inventory', stdout=out)
    healthy = json.loads(out.getvalue())
    assert healthy['status'] == 'ok' and healthy['queue']['queued'] == 1 and healthy['custody']['stored_bytes'] == 0
    assert str(job.pk) not in out.getvalue() and settings.RENDER_ARTIFACT_ROOT not in out.getvalue()
    assert claim_job(RUNNER, IMAGE).pk == job.pk
    RenderJob.objects.filter(pk=job.pk).update(started_at=timezone.now() - timedelta(minutes=16))
    monkeypatch.setattr(magazine_health, 'read_only_mount', lambda root: False)
    out = StringIO()
    with pytest.raises(CommandError):
        call_command('magazine_health', stdout=out)
    degraded = json.loads(out.getvalue())
    assert degraded['queue']['stale_attempts'] == 1
    assert set(degraded['problems']) == {'custody_mount_not_read_only', 'stale_render_attempts'}


@pytest.mark.django_db
def test_quarantine_and_inventory_fail_closed_without_identifiers(approved, storage, settings, monkeypatch):
    from pathlib import Path

    root = Path(settings.RENDER_ARTIFACT_ROOT)
    marker = root / '.restore-pending'
    marker.write_text('synthetic marker')
    body = magazine_health.snapshot(inventory=True, queue_age_seconds=300)
    assert body['problems'] == ['custody_unavailable']
    marker.unlink()
    monkeypatch.setattr(magazine_health, 'reconcile',
        lambda: {'stored_bytes': 1, 'missing': ['fixture-version'], 'orphans': ['fixture-attempt']})
    body = magazine_health.snapshot(inventory=True, queue_age_seconds=300)
    assert body['problems'] == ['custody_inventory_mismatch']
    assert body['custody']['missing_count'] == body['custody']['orphan_count'] == 1
    assert 'fixture-' not in json.dumps(body)
