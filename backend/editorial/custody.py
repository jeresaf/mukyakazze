"""Immutable custody registration and explicit retention transactions."""
from contextlib import ExitStack
from datetime import timedelta
from hashlib import sha256
from uuid import UUID, uuid4

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import connection, transaction
from django.utils.timezone import now as current_time

from accounts.models import AuditEvent, User
from .models import ArtifactVersion, RenderJob
from .render_storage import MAX_OUTPUT, PosixCustody, copy_digest, require, verified_download
from .snapshot_contract import canonical_bytes

Lifecycle = ArtifactVersion.State
PERMISSION = 'editorial.manage_artifact_custody'


class CustodyConflict(ValueError):
    pass


def custody_lock():
    """Serialize custody writes, capacity admission and coordinated backups."""
    with connection.cursor() as cursor:
        cursor.execute('SELECT pg_advisory_xact_lock(%s, %s)', [62136, 4])


def make_manifest(job):
    items = [{**row, 'id': str(row['id'])} for row in job.artifacts.order_by('name').values(
        'id', 'name', 'mime', 'size', 'sha256')]
    require(bool(items) and sum(item['size'] for item in items) <= MAX_OUTPUT, 'Invalid custody inventory.')
    manifest = {
        'schema': 'mukyakazze.artifact-custody/1', 'job_id': str(job.pk), 'attempt_id': str(job.attempt),
        'issue_id': str(job.issue_id), 'issue_version': job.issue_version, 'decision_id': str(job.decision_id),
        'approval_fingerprint': job.fingerprint, 'snapshot_sha256': job.snapshot_sha256,
        'bundle_sha256': job.bundle_sha256, 'bundle_size': job.bundle_size, 'renderer_image_id': job.image_id,
        'runner': job.runner, 'completed_at': job.finished_at.isoformat(),
        'renderer_manifest_sha256': job.manifest_sha256, 'page_count': job.page_count, 'artifacts': items,
    }
    if job.purpose == RenderJob.Purpose.PUBLICATION:
        manifest['render_purpose'] = 'CONTROLLED_PUBLICATION_CANDIDATE'
    return manifest


def manifest_digest(manifest):
    return sha256(canonical_bytes(manifest)).hexdigest()


def expected_inventory(version):
    manifest = make_manifest(version.job)
    require(version.id == version.job.attempt and manifest == version.manifest
            and manifest_digest(manifest) == version.manifest_sha256
            and sum(item['size'] for item in manifest['artifacts']) == version.size,
            'Custody record failed integrity verification.')
    return {item['name']: item for item in manifest['artifacts']}


def verify_version(storage, version):
    files = expected_inventory(version)
    with storage.open_version(version.job_id, version.id) as stored:
        require(set(stored.names()) == set(files), 'Custody inventory mismatch.')
        for name, item in files.items():
            with stored.read(name, item['size']) as source:
                require(copy_digest(source, item['size']) == (item['size'], item['sha256']),
                        'Custody bytes failed integrity verification.')


def deadline(job):
    days = settings.CUSTODY_RETENTION_DAYS
    return job.finished_at + timedelta(days=days) if days else None


def version_for(job):
    manifest = make_manifest(job)
    return ArtifactVersion(id=job.attempt, job=job, manifest=manifest, manifest_sha256=manifest_digest(manifest),
                           size=sum(item['size'] for item in manifest['artifacts']), expires_at=deadline(job))


@transaction.atomic
def adopt(job_id):
    from .render_jobs import record

    custody_lock()
    job = RenderJob.objects.select_for_update().get(pk=job_id, state=RenderJob.State.SUCCEEDED)
    storage = PosixCustody()
    storage.assert_ready()
    existing = ArtifactVersion.objects.filter(job=job).first()
    version = existing or version_for(job)
    verify_version(storage, version)
    if existing is None:
        version.save(force_insert=True)
        record(job, 'custody_adopted', manifest_sha256=version.manifest_sha256, bytes=version.size)
    return version


def downloadable(version, now=None):
    return bool(version and version.state == Lifecycle.AVAILABLE
                and (version.expires_at is None or (now or current_time()) < version.expires_at))


class LockedDownload:
    """FileResponse closes the verified copy and then releases its storage lease."""

    def __init__(self, stream, resources):
        self.stream = stream
        self.resources = resources

    def __getattr__(self, name):
        return getattr(self.stream, name)

    def close(self):
        self.resources.close()


def open_download(job, artifact, *, inventory=None):
    storage = PosixCustody()
    storage.assert_ready()
    with ExitStack() as resources:
        version = resources.enter_context(storage.open_version(job.pk, job.attempt))
        if inventory is not None:
            require(set(version.names()) == inventory, 'Custody inventory mismatch.')
        stream = verified_download(version, artifact)
        resources.callback(stream.close)
        return LockedDownload(stream, resources.pop_all())


def delete_blockers(version):
    blockers = []
    if not settings.CUSTODY_RETENTION_DAYS:
        blockers.append('Configure an approved retention policy first.')
    if version.state not in (Lifecycle.WITHDRAWN, Lifecycle.DELETE_PENDING, Lifecycle.DELETING):
        blockers.append('Withdraw downloads first.')
    if not version.expires_at or version.expires_at > current_time():
        blockers.append('The retention deadline has not passed.')
    if version.held:
        blockers.append('An active retention hold protects these files.')
    if version.references.exists():
        blockers.append('Other records reference this artifact version.')
    return blockers


def summary(version, *, administrative=False):
    if version is None:
        return None
    result = {'version_id': str(version.id), 'state': version.state, 'expires_at': version.expires_at,
              'held': version.held, 'expired': bool(version.expires_at and version.expires_at <= current_time())}
    if administrative:
        result.update(revision=version.revision, bytes=version.size,
                      count=len(version.manifest['artifacts']), delete_blockers=delete_blockers(version),
                      policy_expiry_at=deadline(version.job))
    return result


@transaction.atomic
def change_lifecycle(job_id, actor, *, operation, revision, request_id, reason):
    from .render_jobs import record

    custody_lock()
    principal = User.objects.select_for_update().get(pk=actor.pk)
    if not principal.is_active or principal.session_version != actor.session_version or not principal.has_perm(PERMISSION):
        raise PermissionDenied
    version = ArtifactVersion.objects.select_for_update().get(job_id=job_id)
    previous = AuditEvent.objects.filter(target_id=job_id, action__startswith='render_job_custody_',
                                         details__request_id=str(request_id)).first()
    if previous:
        if (previous.actor_id, previous.action, previous.details.get('reason')) != (
                actor.pk, f'render_job_custody_{operation}', reason):
            raise CustodyConflict('This operation ID is already in use.')
        return version
    if version.revision != revision or version.state in (Lifecycle.DELETING, Lifecycle.DELETED):
        raise CustodyConflict('Refresh the custody impact preview.')
    now = current_time()
    if operation == 'hold' and not version.held:
        version.held = True
        if version.state == Lifecycle.DELETE_PENDING:
            version.state, version.deletion_token = Lifecycle.WITHDRAWN, None
    elif operation == 'release' and version.held:
        version.held = False
    elif operation == 'set_expiry' and version.expires_at is None and deadline(version.job):
        version.expires_at = deadline(version.job)
    elif operation == 'withdraw' and version.state == Lifecycle.AVAILABLE:
        version.state, version.withdrawn_at = Lifecycle.WITHDRAWN, now
        RenderJob.objects.filter(pk=job_id, state=RenderJob.State.SUCCEEDED).update(state=RenderJob.State.EXPIRED)
    elif operation == 'schedule_delete' and not delete_blockers(version) and version.state == Lifecycle.WITHDRAWN:
        version.state, version.deletion_token = Lifecycle.DELETE_PENDING, uuid4()
    else:
        raise CustodyConflict('This lifecycle operation is unavailable for the current custody state.')
    version.revision += 1
    version.save(update_fields=['held', 'state', 'expires_at', 'withdrawn_at', 'deletion_token', 'revision'])
    record(version.job, 'custody_' + operation, principal, request_id=str(request_id), reason=reason,
           version_id=str(version.id), revision=version.revision)
    return version


def fenced_deletion(version_id, token):
    custody_lock()
    version = ArtifactVersion.objects.select_for_update().get(pk=version_id)
    if not token or token != version.deletion_token:
        raise CustodyConflict('The deletion request has changed.')
    if version.state != Lifecycle.DELETED and (version.state not in (Lifecycle.DELETE_PENDING, Lifecycle.DELETING)
                                                or delete_blockers(version)):
        raise CustodyConflict('This version cannot be deleted.')
    return version


def purge(version_id, token, *, apply=False):
    from .render_jobs import record

    with transaction.atomic():
        version = fenced_deletion(version_id, token)
        if not apply or version.state == Lifecycle.DELETED:
            return summary(version, administrative=True)
        storage = PosixCustody()
        storage.assert_ready()
        if version.state == Lifecycle.DELETE_PENDING:
            with storage.open_version(version.job_id, version.id, exclusive=True):
                version.state = Lifecycle.DELETING
                version.revision += 1
                version.save(update_fields=['state', 'revision'])
                record(version.job, 'custody_deletion_started', version_id=str(version.id), deletion_token=str(token))
    with transaction.atomic():
        version = fenced_deletion(version_id, token)
        if version.state == Lifecycle.DELETED:
            return summary(version, administrative=True)
        storage.remove(version.job_id, version.id)
        version.state, version.deleted_at = Lifecycle.DELETED, current_time()
        version.revision += 1
        version.save(update_fields=['state', 'deleted_at', 'revision'])
        record(version.job, 'custody_deleted', version_id=str(version.id), bytes=version.size,
               deletion_token=str(token))
        return summary(version, administrative=True)


@transaction.atomic
def reconcile(*, remove_orphan=None):
    from .render_jobs import record

    custody_lock()
    storage = PosixCustody()
    rows, free = storage.inventory()
    registered = {(version.job_id.hex, version.id.hex): version.state
                  for version in ArtifactVersion.objects.exclude(state=Lifecycle.DELETED)
                  .only('job_id', 'id', 'state')[:4097]}
    require(len(registered) <= 4096, 'Custody registration inventory exceeds bounds.')
    physical = {(job, attempt) for job, attempt, partial, _ in rows if not partial}
    orphans = []
    for job, attempt, partial, size in rows:
        if not partial and (job, attempt) in registered:
            continue
        current = RenderJob.objects.filter(pk=UUID(hex=job)).first()
        safe = bool(current and current.attempt == UUID(hex=attempt) and current.state == RenderJob.State.FAILED)
        orphan = {'job': job, 'attempt': attempt, 'partial': partial, 'bytes': size, 'safe': safe}
        orphans.append(orphan)
        if remove_orphan == (job, attempt, partial):
            if not safe:
                raise CustodyConflict('Only a confirmed failed attempt can be reconciled automatically.')
            storage.remove(current.pk, current.attempt, partial=partial)
            record(current, 'custody_orphan_removed', partial=partial, bytes=size)
    return {'stored_bytes': sum(row[3] for row in rows), 'free_bytes': free,
            'limit_bytes': settings.CUSTODY_CAPACITY_BYTES,
            'orphans': orphans, 'missing': [attempt for job, attempt in sorted(set(registered) - physical)]}
