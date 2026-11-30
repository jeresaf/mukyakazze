from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
from threading import Barrier
from time import monotonic
from uuid import uuid4

import pytest
from django.conf import settings as django_settings
from django.core.management import call_command
from django.db import DatabaseError, IntegrityError, connection, connections, transaction
from django.utils import timezone

from accounts.models import AuditEvent
from editorial.custody import (CustodyConflict, Lifecycle, adopt, change_lifecycle, expected_inventory,
                               open_download, purge, reconcile)
from editorial.custody_backup import pack, restore, verify_restored
from editorial.models import ArtifactReference, ArtifactVersion, RenderJob
from editorial.render_storage import RESTORE_MARKER, PosixCustody, RenderIntegrityError, attempt_path
from editorial.render_worker import process_next, recover
from test_editorial import BASE, occurrences, write  # noqa: F401
from test_magazine_compilation import approved  # noqa: F401
from test_render_gateway import (IMAGE, PDF, PNG, RUNNER, credentials, fixture_renderer, job_url, read_artifact,
                                 storage, submit)  # noqa: F401

pytestmark = pytest.mark.django_db


def render(approved, storage):
    owner, job = submit(approved)
    assert process_next(storage, RUNNER, IMAGE, launch=fixture_renderer) == job.pk
    job.refresh_from_db()
    assert job.state == RenderJob.State.SUCCEEDED
    return owner, job


def change(version, actor, operation, request_id=None):
    return change_lifecycle(version.job_id, actor, operation=operation, revision=version.revision,
                            request_id=request_id or uuid4(), reason='Synthetic custody decision')


def due(monkeypatch):
    original = timezone.now
    monkeypatch.setattr('editorial.custody.current_time', lambda: original() + timedelta(days=2))


def test_manifest_identity_immutable_and_replacement_refused(approved, storage):
    _, job = render(approved, storage)
    version = job.custody
    files = expected_inventory(version)
    assert files['magazine.pdf']['sha256'] == sha256(PDF).hexdigest()
    assert files['magazine.pdf']['id'] == str(job.artifacts.get(name='magazine.pdf').pk)
    assert version.pk == job.attempt
    for field, value in [('bundle_sha256', job.bundle_sha256), ('renderer_image_id', IMAGE),
                         ('decision_id', str(job.decision_id)), ('issue_version', job.issue_version)]:
        assert version.manifest[field] == value
    with pytest.raises(IntegrityError), transaction.atomic():
        ArtifactVersion.objects.filter(pk=version.pk).update(manifest_sha256='0' * 64, revision=2)
    with pytest.raises(RenderIntegrityError), PosixCustody().stage_version(job.pk, job.attempt):
        pytest.fail('Replacement directory was opened')


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_upgrade_adopts_retained_bytes_and_ids(approved, storage):
    owner, job = render(approved, storage)
    # Simulate a legacy success using the 06E.3 schema under a rolled-back
    # migration. The physical file and original artifact rows stay in place.
    call_command('migrate', 'editorial', '0004', interactive=False, verbosity=0)
    call_command('migrate', 'editorial', '0006', interactive=False, verbosity=0)
    path = job_url(job.issue_id) + f'{job.pk}/artifacts/magazine.pdf/'
    assert owner.get(path).status_code == 404
    original = job.artifacts.get(name='magazine.pdf')
    disk = (attempt_path(job) / original.name).stat()
    version = adopt(job.pk)
    assert adopt(job.pk).pk == version.pk == job.attempt
    assert expected_inventory(version)[original.name]['id'] == str(original.pk)
    assert (attempt_path(job) / original.name).stat().st_ino == disk.st_ino
    assert read_artifact(owner, path)[1] == PDF
    outsider, _ = credentials(approved[1])
    assert outsider.get(path).status_code == 404


def test_hold_reference_lease_and_two_step_deletion(approved, storage, settings, monkeypatch):
    settings.CUSTODY_RETENTION_DAYS = 1
    owner, job = render(approved, storage)
    administrator = approved[1]
    version = job.custody
    file = job.artifacts.get(name='magazine.pdf')
    lease = open_download(job, file)
    due(monkeypatch)
    path = job_url(job.issue_id) + f'{job.pk}/artifacts/magazine.pdf/'
    assert owner.get(path).status_code == 404
    try:
        version = change(version, administrator, 'withdraw')
        hold_id = uuid4()
        before = version
        version = change(version, administrator, 'hold', hold_id)
        assert change(before, administrator, 'hold', hold_id).revision == version.revision
        with pytest.raises(CustodyConflict):
            change(version, administrator, 'schedule_delete')
        version = change(version, administrator, 'release')
        reference = ArtifactReference.objects.create(version=version, purpose='synthetic hold reference', reference_id=uuid4())
        with pytest.raises(CustodyConflict):
            change(version, administrator, 'schedule_delete')
        reference.delete()
        version = change(version, administrator, 'schedule_delete')
        token = version.deletion_token
        assert purge(version.pk, token)['state'] == Lifecycle.DELETE_PENDING
        with pytest.raises(BlockingIOError):
            purge(version.pk, token, apply=True)
        version = change(version, administrator, 'hold')
        with pytest.raises(CustodyConflict):
            purge(version.pk, token, apply=True)
        version = change(change(version, administrator, 'release'), administrator, 'schedule_delete')
        with pytest.raises(IntegrityError), transaction.atomic():
            ArtifactReference.objects.create(version=version, purpose='late reference', reference_id=uuid4())
    finally:
        lease.close()
    assert purge(version.pk, version.deletion_token, apply=True)['state'] == Lifecycle.DELETED
    assert purge(version.pk, version.deletion_token, apply=True)['state'] == Lifecycle.DELETED
    assert not attempt_path(job).exists() and job.artifacts.count() == 7
    assert AuditEvent.objects.filter(action='render_job_custody_deleted', target_id=job.pk).count() == 1


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_interrupted_deletion_retains_token_and_retry_audit(approved, storage, settings, monkeypatch):
    settings.CUSTODY_RETENTION_DAYS = 1
    _, job = render(approved, storage)
    due(monkeypatch)
    administrator = approved[1]
    version = change(change(job.custody, administrator, 'withdraw'), administrator, 'schedule_delete')
    original = PosixCustody.remove

    def interrupted(self, job_id, attempt, **options):
        (attempt_path(job) / 'magazine.pdf').unlink()
        raise OSError('synthetic storage interruption')

    monkeypatch.setattr(PosixCustody, 'remove', interrupted)
    with pytest.raises(OSError):
        purge(version.pk, version.deletion_token, apply=True)
    version.refresh_from_db()
    assert version.state == Lifecycle.DELETING
    with pytest.raises(CustodyConflict):
        change(version, administrator, 'hold')
    with pytest.raises(RenderIntegrityError):
        pack(storage / 'interrupted.tar', dump=lambda *_: pytest.fail('Inconsistent snapshot reached pg_dump'))
    monkeypatch.setattr(PosixCustody, 'remove', original)
    assert purge(version.pk, version.deletion_token, apply=True)['state'] == Lifecycle.DELETED


def test_custody_permission_confirmation_and_default_retention(approved, storage):
    owner, job = render(approved, storage)
    administrator, csrf = credentials(approved[1])
    path = job_url(job.issue_id) + f'{job.pk}/custody/'
    assert owner.get(path).status_code == 403
    assert owner.get(BASE + 'artifact-custody/usage/').status_code == 403
    assert administrator.get(BASE + 'artifact-custody/usage/').json()['stored_bytes'] == job.custody.size
    info = administrator.get(path).json()
    assert info['expires_at'] is None and 'policy' in str(info['delete_blockers'])
    body = {'operation': 'withdraw', 'revision': info['revision'], 'request_id': str(uuid4()),
            'reason': 'Synthetic withdrawal', 'confirmed': False}
    assert write(administrator, csrf, 'post', path, body).status_code == 409
    assert administrator.post(path, {**body, 'confirmed': True}, content_type='application/json').status_code == 403
    assert write(administrator, csrf, 'post', path, {**body, 'confirmed': True}).json()['state'] == Lifecycle.WITHDRAWN
    assert attempt_path(job).is_dir()


def test_capacity_and_unavailable_storage_fail_closed(approved, storage, settings):
    settings.CUSTODY_CAPACITY_BYTES = 1
    _, job = submit(approved)
    process_next(storage, RUNNER, IMAGE, launch=fixture_renderer)
    job.refresh_from_db()
    assert job.state == RenderJob.State.FAILED and not job.artifacts.exists()
    settings.CUSTODY_CAPACITY_BYTES = 10 * 1024**2
    owner, good = render(approved, storage)
    missing = Path(settings.RENDER_ARTIFACT_ROOT) / 'missing'
    settings.RENDER_ARTIFACT_ROOT = str(missing)
    assert owner.get(job_url(good.issue_id) + f'{good.pk}/artifacts/magazine.pdf/').status_code == 409


def test_failed_attempt_reconciliation_dry_run_and_fence(approved, storage):
    from editorial.render_jobs import claim_job, fail_job

    _, job = submit(approved)
    attempt = claim_job(RUNNER, IMAGE)
    location = Path(django_settings.RENDER_ARTIFACT_ROOT) / job.pk.hex / f'.{attempt.attempt.hex}.partial'
    location.parent.mkdir(mode=0o700)
    location.mkdir(mode=0o700)
    (location / 'caption.txt').write_bytes(b'partial')
    key = (job.pk.hex, attempt.attempt.hex, True)
    assert not reconcile()['orphans'][0]['safe']
    with pytest.raises(CustodyConflict):
        reconcile(remove_orphan=key)
    assert fail_job(attempt.pk, attempt.attempt, 'INTERRUPTED')
    assert reconcile()['orphans'][0]['safe'] and location.exists()
    reconcile(remove_orphan=key)
    assert not location.exists() and reconcile()['orphans'] == []


@pytest.mark.parametrize('damage', ['missing', 'corrupt', 'unexpected'])
@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_archive_restore_refuses_bad_members_and_leaves_quarantine(approved, storage, settings, monkeypatch, damage):
    _, job = render(approved, storage)
    good, bad = storage / 'good.tar', storage / 'bad.tar'
    pack(good, dump=lambda snapshot, target: target.write_bytes(b'Synthetic database dump'))
    with tarfile.open(good, 'r:') as original, tarfile.open(bad, 'x') as changed:
        for member in original:
            data = original.extractfile(member).read()
            if member.name.endswith('magazine.pdf'):
                if damage == 'missing':
                    continue
                if damage == 'corrupt':
                    data = b'X' + data[1:]
            changed.addfile(member, BytesIO(data))
        if damage == 'unexpected':
            extra = tarfile.TarInfo('unexpected')
            extra.size = 1
            changed.addfile(extra, BytesIO(b'x'))
    target = storage / 'isolated'
    target.mkdir(mode=0o700)
    settings.RENDER_ARTIFACT_ROOT = str(target)
    monkeypatch.setattr('editorial.custody_backup.isolated_target', lambda: None)
    monkeypatch.setattr(connection.introspection, 'table_names', lambda: [])
    with pytest.raises(RenderIntegrityError):
        restore(bad, restore_dump=lambda *_: pytest.fail('Bad archive was restored to PostgreSQL'))
    assert (target / RESTORE_MARKER).is_file()
    with pytest.raises(RenderIntegrityError):
        PosixCustody().assert_ready()
    assert job.custody.state == Lifecycle.AVAILABLE


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_interrupted_pack_has_no_completion_archive(approved, storage):
    render(approved, storage)
    archive = storage / 'interrupted.tar'

    def interrupted(snapshot, output):
        output.write_bytes(b'partial dump')
        raise OSError('synthetic interruption')

    with pytest.raises(OSError):
        pack(archive, dump=interrupted)
    assert not archive.exists()


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_interruption_after_restore_keeps_downloads_quarantined(approved, storage, settings, monkeypatch):
    owner, job = render(approved, storage)
    archive = storage / 'good.tar'
    pack(archive, dump=lambda snapshot, target: target.write_bytes(b'Synthetic database dump'))
    target = storage / 'isolated'
    target.mkdir(mode=0o700)
    settings.RENDER_ARTIFACT_ROOT = str(target)
    monkeypatch.setattr('editorial.custody_backup.isolated_target', lambda: None)
    monkeypatch.setattr(connection.introspection, 'table_names', lambda: [])

    def interrupted(_):
        raise OSError('synthetic interruption after staging complete files')

    with pytest.raises(OSError):
        restore(archive, restore_dump=interrupted)
    path = job_url(job.issue_id) + f'{job.pk}/artifacts/magazine.pdf/'
    assert owner.get(path).status_code == 409 and (target / RESTORE_MARKER).is_file()
    assert verify_restored(archive)['versions'] == 1
    assert owner.get(path).status_code == 403
    owner, _ = credentials(approved[0])
    assert read_artifact(owner, path)[1] == PDF


def test_interrupted_registration_leaves_inaccessible_attempt(approved, storage, monkeypatch):
    owner, job = submit(approved)

    def commit_interrupted(*args):
        raise DatabaseError('synthetic interruption after storage rename')

    monkeypatch.setattr('editorial.render_jobs.complete_job', commit_interrupted)
    with pytest.raises(DatabaseError):
        process_next(storage, RUNNER, IMAGE, launch=fixture_renderer)
    job.refresh_from_db()
    assert job.state == RenderJob.State.RUNNING and attempt_path(job).exists()
    assert not job.artifacts.exists() and not ArtifactVersion.objects.filter(pk=job.attempt).exists()
    path = job_url(job.issue_id) + f'{job.pk}/artifacts/magazine.pdf/'
    assert owner.get(path).status_code == 404
    assert not reconcile()['orphans'][0]['safe']
    monkeypatch.setattr('editorial.render_worker.RECOVERY_AGE', timedelta())
    assert recover(storage, RUNNER, job.pk, reconcile=lambda *_: None)
    assert not attempt_path(job).exists()


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_concurrent_imports_share_capacity(approved, storage, settings):
    settings.RENDER_WORKER_LIMIT = 2
    _, first = submit(approved)
    _, second = submit(approved)
    settings.CUSTODY_CAPACITY_BYTES = 6 * len(PNG)  # one synthetic version, not two
    barrier = Barrier(2)

    def launch(*args):
        fixture_renderer(*args)
        barrier.wait(timeout=30)

    def work(index):
        try:
            return process_next(storage, f'{RUNNER}-{index}', IMAGE, launch=launch)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert set(pool.map(work, range(2))) == {first.pk, second.pk}
    assert ArtifactVersion.objects.count() == 1
    assert RenderJob.objects.filter(state=RenderJob.State.FAILED).count() == 1


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_concurrent_hold_and_withdraw_require_current_revision(approved, storage, settings, monkeypatch):
    settings.CUSTODY_RETENTION_DAYS = 1
    _, job = render(approved, storage)
    version, admin = job.custody, approved[1]
    due(monkeypatch)
    barrier = Barrier(2)

    def apply(action):
        try:
            barrier.wait(timeout=30)
            return change(version, admin, action).revision
        except CustodyConflict:
            return None
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        result = list(pool.map(apply, ['hold', 'withdraw']))
    assert result.count(2) == result.count(None) == 1
    version.refresh_from_db()
    assert version.revision == 2
    assert (version.state, version.held) in [(Lifecycle.AVAILABLE, True), (Lifecycle.WITHDRAWN, False)]


@pytest.mark.skipif(os.getenv('MUK_CUSTODY_REAL_BACKUP') != '1', reason='requires isolated PostgreSQL clients, age and rclone')
@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_real_joint_encrypted_backup_and_isolated_restore(approved, storage, settings, monkeypatch):
    from editorial.models import PublicationVersion
    from test_editorial import staff, write
    from test_publication import attachment, confirmation, grant_to, publish

    settings.DEBUG = settings.MAGAZINE_SIMULATION = True
    original_session, job = render(approved, storage)
    version = job.custody
    _, publication_path, edition, publisher = publish(approved, storage)
    recipient, _, account = staff('Collector')
    receipt_path = attachment(grant_to(publication_path, publisher, account))
    assert read_artifact(recipient, receipt_path)[1] == PDF
    fixture = storage / 'backup'
    fixture.mkdir(mode=0o700)
    remote, identity = fixture / 'remote', fixture / 'identity'
    remote.mkdir(mode=0o700)
    cfg = connection.settings_dict
    environment = {**os.environ, 'PGDATABASE': cfg['NAME'], 'PGUSER': cfg['USER'], 'PGPASSWORD': cfg['PASSWORD'],
                   'PGHOST': cfg['HOST'], 'PGPORT': cfg['PORT'] or '5432', 'MUK_BACKUP_REMOTE': f'fixture:{remote}',
                   'RCLONE_CONFIG': str(fixture / 'rclone.conf'), 'MUK_RENDER_ARTIFACT_ROOT': settings.RENDER_ARTIFACT_ROOT}
    subprocess.run(['age-keygen', '-o', identity], check=True, capture_output=True)
    environment['MUK_BACKUP_RECIPIENT'] = subprocess.check_output(['age-keygen', '-y', identity], text=True).strip()
    subprocess.run(['rclone', 'config', 'create', 'fixture', 'local'], env=environment, check=True, capture_output=True)
    script = Path(__file__).resolve().parents[2] / 'scripts' / 'backup-encrypted.py'
    started = monotonic()
    receipt = fixture / 'custody-completion.json'
    evidence = json.loads(subprocess.check_output([sys.executable, script, 'backup-custody', '--completion-receipt', receipt],
                                                   env=environment, timeout=300))
    checked = json.loads(subprocess.check_output([sys.executable, script, 'check-custody-receipt', receipt, '--max-age-minutes', '60']))
    assert checked['status'] == 'fresh'
    ciphertext, archive = fixture / 'checked.age', fixture / 'recovery.tar'
    subprocess.run([sys.executable, script, 'fetch', evidence['backup_id'], ciphertext], env=environment, check=True, capture_output=True)
    subprocess.run(['age', '--decrypt', '-i', identity, '-o', archive, ciphertext], check=True, capture_output=True)
    assert evidence['ciphertext_bytes'] > 0
    print(f'Synthetic joint backup and verified fetch completed in {monotonic() - started:.2f}s')
    database_name = 'muk_custody_restore_' + uuid4().hex[:12]
    old_name = cfg['NAME']
    with connection.cursor() as cursor:
        cursor.execute('CREATE DATABASE ' + database_name)
    try:
        target = fixture / 'isolated'
        target.mkdir(mode=0o700)
        settings.RENDER_ARTIFACT_ROOT = str(target)
        monkeypatch.setenv('MUK_CUSTODY_RESTORE', 'isolated')
        connection.close()
        cfg['NAME'] = database_name
        assert restore(archive)['versions'] == 2
        restored = ArtifactVersion.objects.get(pk=version.pk)
        assert restored.manifest == version.manifest and restored.job_id == job.pk
        owner, _ = credentials(restored.job.requested_by)
        path = job_url(job.issue_id) + f'{job.pk}/artifacts/magazine.pdf/'
        assert original_session.get(path).status_code == 403
        assert read_artifact(owner, path)[1] == PDF
        outsider, _ = credentials(approved[1])
        assert outsider.get(path).status_code == 404
        assert recipient.get(receipt_path).status_code == 403
        fresh_recipient, _ = credentials(account)
        recovered = PublicationVersion.objects.get(pk=edition['id'])
        assert recovered.quarantined and recovered.state == PublicationVersion.State.RELEASED
        assert fresh_recipient.get(receipt_path).status_code == 404
        reviewer, token = credentials(publisher[2])
        decision = confirmation(action='reconcile', evidence={'reconciliation': 'Synthetic isolated journal comparison'})
        result = write(reviewer, token, 'post', publication_path, decision)
        assert result.status_code == 200, result.content
        assert read_artifact(fresh_recipient, receipt_path)[1] == PDF
    finally:
        connection.close()
        cfg['NAME'] = old_name
        with connection.cursor() as cursor:
            cursor.execute('DROP DATABASE ' + database_name)
