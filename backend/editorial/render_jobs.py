"""Transaction boundaries for the staff rendering gateway and its dispatcher."""
from datetime import timedelta
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import connection, transaction
from django.utils import timezone

from accounts.models import User
from accounts.services import audit
from .bundle_api import load_asset
from .bundle_contract import build_bundle
from .compilation import compile_snapshot
from .custody import custody_lock, version_for
from .models import RenderArtifact, RenderJob
from .render_storage import RenderIntegrityError, import_artifacts
from .snapshot_contract import SnapshotConflict

State = RenderJob.State
ACTIVE = (State.QUEUED, State.RUNNING)


class RenderCapacity(Exception):
    pass


def admission_lock():
    # Independent from the existing catalog advisory lock. Admission and claims
    # share this lock so all web and worker processes enforce the same quotas.
    with connection.cursor() as cursor:
        cursor.execute('SELECT pg_advisory_xact_lock(%s, %s)', [62136, 3])


def record(job, action, actor=None, **details):
    audit(actor, 'render_job_' + action, job.pk, issue_id=str(job.issue_id),
          requested_by=str(job.requested_by_id), issue_version=job.issue_version,
          attempt=str(job.attempt) if job.attempt else None, **details)


@transaction.atomic
def submit_job(*, actor, issue_id, request_id, expected_version, fingerprint, decision_id, purpose=RenderJob.Purpose.PREVIEW):
    admission_lock()
    user = User.objects.select_for_update().get(pk=actor.pk)
    if (user.session_version != actor.session_version or purpose not in RenderJob.Purpose.values
            or (purpose == RenderJob.Purpose.PUBLICATION and not user.has_perm('editorial.prepare_magazine'))):
        raise PermissionDenied
    existing = RenderJob.objects.filter(requested_by=user, issue_id=issue_id, request_id=request_id).first()
    if existing and (existing.issue_version, existing.fingerprint, existing.decision_id, existing.session_version, existing.purpose) != (
            expected_version, fingerprint, decision_id, user.session_version, purpose):
        raise SnapshotConflict('This request ID is bound to a different revision or session.')
    if existing is None:
        active = RenderJob.objects.filter(state__in=ACTIVE)
        recent = RenderJob.objects.filter(requested_by=user, created_at__gte=timezone.now()-timedelta(hours=1))
        if active.filter(requested_by=user).count() >= settings.RENDER_USER_ACTIVE_LIMIT or recent.count() >= settings.RENDER_USER_HOURLY_LIMIT:
            raise RenderCapacity('Your render job limit was reached. Try again later.')
        if active.count() >= settings.RENDER_QUEUE_LIMIT or RenderJob.objects.filter(
                state__in=(*ACTIVE, State.SUCCEEDED)).count() >= settings.RENDER_RETAINED_LIMIT:
            raise RenderCapacity('The render queue is at capacity. Try again later.')
    compiled = compile_snapshot(actor=user, issue_id=issue_id, expected_version=expected_version,
                                fingerprint=fingerprint, decision_id=decision_id)
    if existing:
        if existing.snapshot_sha256 != compiled['sha256']:
            raise SnapshotConflict('The approved snapshot changed.')
        return existing
    job = RenderJob.objects.create(issue_id=issue_id, requested_by=user, request_id=request_id,
                                   session_version=user.session_version, issue_version=expected_version,
                                   decision_id=decision_id, fingerprint=fingerprint, snapshot_sha256=compiled['sha256'],
                                   purpose=purpose)
    record(job, 'submitted', user, snapshot_sha256=job.snapshot_sha256)
    return job


def check_revision(job):
    """Call inside an atomic transaction to retain the existing approval locks."""
    user = User.objects.select_for_update().get(pk=job.requested_by_id)
    if (user.session_version != job.session_version
            or (job.purpose == RenderJob.Purpose.PUBLICATION and not user.has_perm('editorial.prepare_magazine'))):
        raise PermissionDenied
    compiled = compile_snapshot(actor=user, issue_id=job.issue_id, expected_version=job.issue_version,
                                fingerprint=job.fingerprint, decision_id=job.decision_id)
    if compiled['sha256'] != job.snapshot_sha256:
        raise SnapshotConflict('The approved snapshot changed.')
    return compiled


@transaction.atomic
def claim_job(runner, image_id):
    admission_lock()
    if RenderJob.objects.filter(state=State.RUNNING).count() >= settings.RENDER_WORKER_LIMIT:
        return None
    job = RenderJob.objects.select_for_update(skip_locked=True).filter(state=State.QUEUED).order_by('created_at', 'id').first()
    if job is None:
        return None
    job.state, job.attempt, job.started_at = State.RUNNING, uuid4(), timezone.now()
    job.runner, job.image_id = runner, image_id
    job.save(update_fields=['state', 'attempt', 'started_at', 'runner', 'image_id'])
    record(job, 'started', image_id=image_id, runner=runner)
    return job


def lock_attempt(job_id, attempt):
    return RenderJob.objects.select_for_update().filter(pk=job_id, attempt=attempt, state=State.RUNNING).first()


@transaction.atomic
def prepare_bundle(job_id, attempt):
    job = lock_attempt(job_id, attempt)
    if job is None or job.bundle_sha256:
        return None
    compiled = check_revision(job)
    try:
        return build_bundle(compiled, load_asset)
    except SnapshotConflict as exc:
        raise RenderIntegrityError('Approved bundle could not be verified.') from exc


@transaction.atomic
def bind_bundle(job_id, attempt, digest, size):
    job = lock_attempt(job_id, attempt)
    if job is None or job.bundle_sha256:
        return False
    check_revision(job)
    job.bundle_sha256, job.bundle_size = digest, size
    job.save(update_fields=['bundle_sha256', 'bundle_size'])
    return True


@transaction.atomic
def authorize_execution(job_id, attempt):
    job = lock_attempt(job_id, attempt)
    if job is None or not job.bundle_sha256:
        return False
    check_revision(job)
    return True


@transaction.atomic
def complete_job(job_id, attempt, manifest_sha256, page_count, artifacts):
    job = lock_attempt(job_id, attempt)
    if job is None or not job.bundle_sha256:
        return False
    check_revision(job)
    RenderArtifact.objects.bulk_create(RenderArtifact(job=job, **entry) for entry in artifacts)
    job.state, job.finished_at = State.SUCCEEDED, timezone.now()
    job.manifest_sha256, job.page_count = manifest_sha256, page_count
    job.save(update_fields=['state', 'finished_at', 'manifest_sha256', 'page_count'])
    version = version_for(job)
    version.save(force_insert=True)
    record(job, 'succeeded', artifact_count=len(artifacts), bundle_sha256=job.bundle_sha256,
           manifest_sha256=manifest_sha256, custody_sha256=version.manifest_sha256)
    return True


@transaction.atomic
def register_outputs(job_id, attempt, output):
    custody_lock()
    job = lock_attempt(job_id, attempt)
    if job is None or not job.bundle_sha256:
        return False
    # The storage rename and database commit are deliberately ordered. An
    # interrupted commit leaves an unregistered attempt, never a downloadable one.
    return complete_job(job_id, attempt, *import_artifacts(job, output))


@transaction.atomic
def fail_job(job_id, attempt, failure, *, recovered=False):
    job = lock_attempt(job_id, attempt)
    if job is None:
        return False
    job.state, job.finished_at, job.failure = State.FAILED, timezone.now(), failure
    job.save(update_fields=['state', 'finished_at', 'failure'])
    record(job, 'recovered' if recovered else 'failed', failure=failure)
    return True


@transaction.atomic
def flag_interruption(job_id, attempt):
    job = lock_attempt(job_id, attempt)
    if job:
        record(job, 'recovery_required', failure='CONTAINER_OWNERSHIP_UNCERTAIN')
