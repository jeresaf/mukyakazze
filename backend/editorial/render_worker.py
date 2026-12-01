"""Operator-side dispatcher. This module is never called by an HTTP handler."""
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
import os
import re
import shutil
import subprocess

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone

from isolated_renderer import IMAGE_ID, reconcile_container, render_container
from operational_trace import job_link
from .custody import custody_lock
from .models import ArtifactVersion, RenderJob
from .render_jobs import (State, authorize_execution, bind_bundle, claim_job, fail_job,
                          flag_interruption, prepare_bundle, register_outputs)
from .render_storage import (MAX_BUNDLE, PosixCustody, RenderIntegrityError, artifact_root,
                             copy_digest, open_directory, open_regular, require)
from .snapshot_contract import SnapshotConflict

RUNNER = re.compile(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}')
RECOVERY_AGE = timedelta(minutes=15)


def worker_root(raw):
    root = Path(raw)
    custody = artifact_root()
    require(root.is_absolute() and root.resolve() == root and root != custody
            and root not in custody.parents and custody not in root.parents,
            'Configure a separate absolute, canonical render scratch directory.')
    info = root.stat()
    require(root.is_dir() and info.st_uid == os.getuid() and not info.st_mode & 0o077,
            'Render scratch must be private and owned by the dispatcher.')
    with open_directory(artifact_root()):
        pass
    return root


@contextmanager
def host_fence(root, job):
    import fcntl

    path = root / job.attempt.hex
    path.mkdir(mode=0o700, exist_ok=True)
    with open_directory(path) as fd:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield path


def remove_tree(path):
    try:
        shutil.rmtree(path)
    except FileNotFoundError:
        pass


@transaction.atomic
def remove_failed_custody(job):
    custody_lock()
    if (RenderJob.objects.filter(pk=job.pk, attempt=job.attempt, state=State.FAILED).exists()
            and not ArtifactVersion.objects.filter(pk=job.attempt).exists()):
        storage = PosixCustody()
        storage.assert_ready()
        storage.remove(job.pk, job.attempt, partial=True)
        storage.remove(job.pk, job.attempt)


def container_name(job):
    return 'muk-render-' + job.attempt.hex


def process_next(root, runner, image, *, launch=render_container):
    require(RUNNER.fullmatch(runner) and IMAGE_ID.fullmatch(image), 'Invalid dispatcher or image identity.')
    job = claim_job(runner, image)
    if job is None:
        return None
    job_link(job.pk, 'claimed')
    with host_fence(root, job) as scratch:
        uncertain = False

        def container_changed(container):
            nonlocal uncertain
            uncertain = container is not None

        def before_start():
            with open_directory(scratch) as directory, open_regular(directory, 'input.zip', MAX_BUNDLE) as source:
                require(copy_digest(source, MAX_BUNDLE) == (job.bundle_size, job.bundle_sha256),
                        'Render input changed after preparation.')
            if not authorize_execution(job.pk, job.attempt):
                raise RenderIntegrityError('Attempt has lost its execution claim.')

        try:
            prepared = prepare_bundle(job.pk, job.attempt)
            if prepared is None:
                return job.pk
            bundle, digest = prepared
            input_path = scratch / 'input.zip'
            with bundle, input_path.open('xb') as destination:
                size, actual = copy_digest(bundle, MAX_BUNDLE, destination)
                require(actual == digest, 'Frozen bundle did not match its digest.')
                os.fchmod(destination.fileno(), 0o400)
                destination.flush()
                os.fsync(destination.fileno())
            if not bind_bundle(job.pk, job.attempt, digest, size):
                return job.pk
            job.bundle_sha256, job.bundle_size = digest, size
            output = scratch / 'output'
            output.mkdir(mode=0o700)
            try:
                options = {'publication_candidate': True} if job.purpose == RenderJob.Purpose.PUBLICATION else {}
                launch(container_name(job), input_path, output, digest, image, container_changed, before_start, **options)
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                if uncertain:
                    flag_interruption(job.pk, job.attempt)
                    job_link(job.pk, 'interrupted')
                    return job.pk
                if isinstance(exc, (SnapshotConflict, RenderIntegrityError)):
                    raise
                failure = 'RENDER_FAILED'
            else:
                try:
                    registered = register_outputs(job.pk, job.attempt, output / 'artifacts')
                except SnapshotConflict:
                    raise
                except (OSError, ValueError, RecursionError) as exc:
                    raise RenderIntegrityError('Generated artifact verification failed.') from exc
                if registered:
                    remove_tree(scratch)
                    job_link(job.pk, 'completed')
                return job.pk
        except (SnapshotConflict, PermissionDenied):
            failure = 'APPROVAL_CHANGED'
        except (OSError, RenderIntegrityError):
            failure = 'INTEGRITY_FAILED'
        # Remove attempt files only after the database confirms failure. A
        # lost completion response must leave any committed artifact untouched.
        if fail_job(job.pk, job.attempt, failure):
            job_link(job.pk, 'failed')
            remove_failed_custody(job)
            remove_tree(scratch)
    return job.pk


def recover(root, runner, job_id, *, reconcile=reconcile_container):
    job = RenderJob.objects.get(pk=job_id, runner=runner, state=State.RUNNING)
    require(timezone.now() - job.started_at >= RECOVERY_AGE, 'The job has not reached the recovery window.')
    with host_fence(root, job) as scratch:
        if not RenderJob.objects.filter(pk=job_id, attempt=job.attempt, state=State.RUNNING).exists():
            return False
        reconcile(container_name(job), job.image_id)
        if not fail_job(job_id, job.attempt, 'INTERRUPTED', recovered=True):
            return False
        job_link(job.pk, 'reconciled')
        remove_failed_custody(job)
        remove_tree(scratch)
        return True
