from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from hashlib import sha256
from io import BytesIO
import json
import os
import subprocess
from time import monotonic
from threading import Barrier
from uuid import UUID, uuid4
from zipfile import ZipFile

import pytest
from PIL import Image
from django.db import IntegrityError, connections, transaction
from django.db.models import F
from django.test import Client
from django.utils import timezone

from accounts.models import AuditEvent, User
from catalog.models import MediaAsset
from editorial.models import Issue, RenderArtifact, RenderJob
from editorial.render_jobs import (RenderCapacity, State, authorize_execution, bind_bundle, claim_job,
                                   complete_job, fail_job, submit_job)
from editorial.render_storage import attempt_path
from editorial.render_worker import process_next, recover
from editorial.custody import change_lifecycle
from test_editorial import BASE, PASSWORD, occurrences, review_action, staff, write  # noqa: F401
from test_magazine_compilation import approved  # noqa: F401

pytestmark = pytest.mark.django_db
RUNNER = 'synthetic-linux'
IMAGE = 'sha256:' + 'a' * 64
REAL_IMAGE = os.getenv('MUK_GATEWAY_REAL_RENDER_IMAGE')
PDF = b'%PDF-1.4\nSynthetic gateway fixture\n%%EOF\n'


def png_fixture():
    with BytesIO() as output:
        Image.new('RGB', (1080, 1350)).save(output, format='PNG')
        return output.getvalue()


PNG = png_fixture()


@pytest.fixture(autouse=True)
def storage(settings, tmp_path):
    artifacts, scratch = tmp_path / 'custody', tmp_path / 'scratch'
    artifacts.mkdir(mode=0o700)
    scratch.mkdir(mode=0o700)
    settings.RENDER_ARTIFACT_ROOT = str(artifacts)
    return scratch


def credentials(user):
    client = Client(enforce_csrf_checks=True)
    token = client.get(BASE + 'auth/session/').json()['csrf_token']
    response = write(client, token, 'post', BASE + 'auth/login/', {'email': user.email, 'password': PASSWORD})
    assert response.status_code == 200
    return client, response.json()['csrf_token']


def binding(state, **changes):
    return {'expected_version': state['version'], 'fingerprint': state['fingerprint'],
            'decision_id': state['decision_id'], 'request_id': str(uuid4()), **changes}


def job_url(issue_id):
    return BASE + f'issues/{issue_id}/render-jobs/'


def submit(approved, **changes):
    editor, _, issue_id, state, *_ = approved
    client, token = credentials(editor)
    response = write(client, token, 'post', job_url(issue_id), binding(state, **changes))
    assert response.status_code == 202, response.content
    return client, RenderJob.objects.get(pk=response.json()['id'])


def fixture_renderer(name, bundle, output, digest, image, container_changed, before_start, *, publication_candidate=False):
    before_start()
    with ZipFile(bundle) as archive:
        snapshot = json.loads(archive.read('snapshot.json'))
    assert sha256(bundle.read_bytes()).hexdigest() == digest
    destination = output / 'artifacts'
    destination.mkdir(mode=0o700)
    files = {'magazine.pdf': PDF, 'magazine.html': b'<!doctype html>fixture', 'caption.txt': b'Internal fixture\n',
             'geometry.json': b'{}', **{f'page-{i:02}.png': PNG for i in range(1, 6)}}
    for path, payload in files.items():
        (destination / path).write_bytes(payload)
    (destination / 'manifest.json').write_text(json.dumps({
        'schema': 'mukyakazze.magazine.export/1',
        'purpose': 'CONTROLLED_PUBLICATION_CANDIDATE' if publication_candidate else 'INTERNAL_EDITORIAL_PREVIEW',
        'bundle_sha256': digest, 'snapshot_sha256': snapshot['sha256'], 'page_count': 5,
        'files': [{'path': path, 'sha256': sha256(payload).hexdigest(), 'size_bytes': len(payload)}
                  for path, payload in files.items()],
    }), encoding='utf-8')


def read_artifact(client, path):
    response = client.get(path)
    assert response.status_code == 200, getattr(response, 'data', None)
    # Consume the response without closing pytest-django's guarded connection
    # through Django's request_finished signal.
    try:
        return response, b''.join(response.streaming_content)
    finally:
        from django.db import close_old_connections
        from django.core.signals import request_finished
        request_finished.disconnect(close_old_connections)
        try:
            response.close()
        finally:
            request_finished.connect(close_old_connections)


def test_authentication_csrf_roles_and_strict_submission(approved):
    editor, _, issue_id, state, *_ = approved
    client, token = credentials(editor)
    path, body = job_url(issue_id), binding(state)
    assert Client().get(path).status_code == 403
    assert Client().post(path, body, content_type='application/json').status_code == 403
    assert client.post(path, body, content_type='application/json').status_code == 403
    assert write(client, token, 'post', path, {**body, 'output_path': '/tmp/unsafe'}).status_code == 400
    assert write(client, token, 'post', path, {**body, 'expected_version': state['version'] + 1}).status_code == 409
    for role in ('Collector', 'Verifier', 'Publisher'):
        outsider, csrf, _ = staff(role)
        assert outsider.get(path).status_code == 403
        assert write(outsider, csrf, 'post', path, body).status_code == 403
    assert RenderJob.objects.count() == 0


def test_idempotent_submission_and_capacity(approved, settings):
    settings.RENDER_USER_ACTIVE_LIMIT = 1
    settings.RENDER_QUEUE_LIMIT = 1
    editor, approver, issue_id, state, *_ = approved
    client, token = credentials(editor)
    second, second_token = credentials(approver)
    path, body = job_url(issue_id), binding(state)
    first = write(client, token, 'post', path, body)
    assert first.status_code == 202
    assert write(client, token, 'post', path, body).json()['id'] == first.json()['id']
    assert write(client, token, 'post', path, {**body, 'fingerprint': '0' * 64}).status_code == 409
    assert 'Your render' in write(client, token, 'post', path, binding(state)).json()['message']
    assert 'at capacity' in write(second, second_token, 'post', path, binding(state)).json()['message']
    assert AuditEvent.objects.filter(action='render_job_submitted').count() == 1
    claim = claim_job(RUNNER, IMAGE)
    assert fail_job(claim.pk, claim.attempt, 'RENDER_FAILED')
    settings.RENDER_USER_HOURLY_LIMIT = 1
    assert write(client, token, 'post', path, binding(state)).status_code == 429


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_concurrent_submissions_and_claims(approved, settings):
    settings.RENDER_USER_ACTIVE_LIMIT = 1
    editor, approver, issue_id, state, *_ = approved
    args = binding(state)
    args.update(request_id=UUID(args['request_id']), decision_id=UUID(args['decision_id']))

    def parallel(fn):
        barrier = Barrier(2)

        def invoke(index):
            try:
                barrier.wait(timeout=15)
                return fn(index)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(invoke, range(2)))

    def request(user, key):
        try:
            return submit_job(actor=user, issue_id=issue_id, **{**args, 'request_id': key}).pk
        except RenderCapacity:
            return None

    duplicates = parallel(lambda _: request(editor, args['request_id']))
    assert duplicates == [RenderJob.objects.get().pk] * 2
    competing = parallel(lambda _: request(approver, uuid4()))
    assert sum(job is not None for job in competing) == 1
    claimed = parallel(lambda index: claim_job(RUNNER, IMAGE))
    assert sum(job is not None for job in claimed) == 1
    assert AuditEvent.objects.filter(action='render_job_started').count() == 1


def test_immutable_revision_and_attempt_fencing(approved):
    _, job = submit(approved)
    with pytest.raises(IntegrityError), transaction.atomic():
        RenderJob.objects.filter(pk=job.pk).update(issue_version=job.issue_version + 1)
    attempt = claim_job(RUNNER, IMAGE)
    assert not bind_bundle(job.pk, uuid4(), 'a' * 64, 12)
    assert bind_bundle(job.pk, attempt.attempt, 'a' * 64, 12)
    assert not bind_bundle(job.pk, attempt.attempt, 'b' * 64, 12)
    assert not complete_job(job.pk, uuid4(), 'c' * 64, 5, [])
    assert fail_job(job.pk, attempt.attempt, 'INTERRUPTED', recovered=True)
    assert not authorize_execution(job.pk, attempt.attempt)
    assert not complete_job(job.pk, attempt.attempt, 'c' * 64, 5, [])


def test_stale_approval_and_revoked_requester_at_execution(approved, storage):
    editor, approver, issue_id, state, *_ = approved
    _, first = submit(approved)
    client, token = credentials(approver)
    response = write(client, token, 'post', job_url(issue_id), binding(state))
    assert response.status_code == 202
    second = RenderJob.objects.get(pk=response.json()['id'])
    User.objects.filter(pk=editor.pk).update(session_version=F('session_version') + 1)
    assert process_next(storage, RUNNER, IMAGE, launch=lambda *_: pytest.fail('Revoked user reached renderer')) == first.pk
    Issue.objects.filter(pk=issue_id).update(version=F('version') + 1)
    assert process_next(storage, RUNNER, IMAGE, launch=lambda *_: pytest.fail('Stale approval reached renderer')) == second.pk
    for job in (first, second):
        job.refresh_from_db()
        assert (job.state, job.failure) == (State.FAILED, 'APPROVAL_CHANGED')


def test_revoked_session_and_media_permission_block_retrieval(approved, storage):
    editor, _, issue_id, *_ = approved
    client, job = submit(approved)
    process_next(storage, RUNNER, IMAGE, launch=fixture_renderer)
    path = job_url(issue_id) + f'{job.pk}/artifacts/magazine.pdf/'
    User.objects.filter(pk=editor.pk).update(session_version=F('session_version') + 1)
    assert client.get(path).status_code == 403
    fresh, _ = credentials(editor)
    assert fresh.get(path).status_code == 403
    editor.groups.clear()
    assert fresh.get(job_url(issue_id)).status_code == 403


def test_tampered_approved_media_fails_before_launch(approved, storage):
    _, job = submit(approved)
    asset = MediaAsset.objects.get(pk=Issue.objects.get(pk=job.issue_id).cover_photo_id)
    MediaAsset.objects.filter(pk=asset.pk).update(content=bytes(asset.size_bytes))
    process_next(storage, RUNNER, IMAGE, launch=lambda *_: pytest.fail('Tampered media reached renderer'))
    job.refresh_from_db()
    assert (job.state, job.failure) == (State.FAILED, 'INTEGRITY_FAILED')


def test_approval_changed_during_render_cannot_register_files(approved, storage):
    client, job = submit(approved)

    def change_revision(*args):
        fixture_renderer(*args)
        Issue.objects.filter(pk=job.issue_id).update(version=F('version') + 1)

    process_next(storage, RUNNER, IMAGE, launch=change_revision)
    job.refresh_from_db()
    assert (job.state, job.failure) == (State.FAILED, 'APPROVAL_CHANGED')
    assert not job.artifacts.exists() and not attempt_path(job).exists()
    assert client.get(job_url(job.issue_id) + f'{job.pk}/artifacts/magazine.pdf/').status_code == 404


def test_verified_downloads_owner_only_staleness_and_expiry(approved, storage):
    _, approver, issue_id, *_ = approved
    owner, job = submit(approved)
    assert process_next(storage, RUNNER, IMAGE, launch=fixture_renderer) == job.pk
    job.refresh_from_db()
    assert job.state == State.SUCCEEDED and job.page_count == 5 and job.bundle_sha256
    path = job_url(issue_id) + f'{job.pk}/'
    second, _ = credentials(approver)
    assert second.get(job_url(issue_id)).json()['count'] == 0
    assert second.get(path).status_code == 404
    assert second.get(path + 'artifacts/magazine.pdf/').status_code == 404
    assert Client().get(path + 'artifacts/magazine.pdf/').status_code == 403
    assert owner.get(path + 'artifacts/magazine.html/').status_code == 404
    assert owner.get(path + 'artifacts/%2e%2e%2fmagazine.pdf/').status_code == 404
    result, payload = read_artifact(owner, path + 'artifacts/magazine.pdf/')
    assert payload == PDF and result['X-Artifact-SHA256'] == sha256(PDF).hexdigest()
    assert result['X-Snapshot-SHA256'] == job.snapshot_sha256 and result['Cache-Control'] == 'private, no-store'
    assert result['X-Content-Type-Options'] == 'nosniff'
    assert AuditEvent.objects.filter(action='render_job_artifact_retrieved', target_id=job.pk).count() == 1
    Issue.objects.filter(pk=issue_id).update(version=F('version') + 1)
    assert owner.get(path + 'artifacts/magazine.pdf/').status_code == 409
    change_lifecycle(job.pk, approver, operation='withdraw', revision=job.custody.revision,
                     request_id=uuid4(), reason='Synthetic withdrawal')
    assert owner.get(path).json()['state'] == State.EXPIRED
    assert owner.get(path + 'artifacts/magazine.pdf/').status_code == 404
    assert attempt_path(job).exists()  # withdrawal preserves bytes for controlled deletion


@pytest.mark.parametrize('tamper', ['wrong-snapshot', 'changed-pdf', 'wrong-type', 'symlink', 'traversal', 'incomplete'])
def test_untrusted_renderer_output_never_available(approved, storage, tamper):
    client, job = submit(approved)

    def corrupt(name, bundle, output, digest, image, changed, start):
        fixture_renderer(name, bundle, output, digest, image, changed, start)
        directory = output / 'artifacts'
        pdf = directory / 'magazine.pdf'
        manifest = directory / 'manifest.json'
        data = json.loads(manifest.read_text())
        if tamper == 'wrong-snapshot':
            data['snapshot_sha256'] = '0' * 64
        elif tamper == 'changed-pdf':
            pdf.write_bytes(PDF[:-1] + b'X')
        elif tamper == 'wrong-type':
            pdf.write_bytes(b'Not an allowed file')
            entry = next(entry for entry in data['files'] if entry['path'] == pdf.name)
            entry.update(size_bytes=pdf.stat().st_size, sha256=sha256(pdf.read_bytes()).hexdigest())
        elif tamper == 'symlink':
            pdf.unlink()
            pdf.symlink_to(bundle)
        elif tamper == 'traversal':
            data['files'][0]['path'] = '../input.zip'
        else:
            pdf.unlink()
        manifest.write_text(json.dumps(data))

    process_next(storage, RUNNER, IMAGE, launch=corrupt)
    job.refresh_from_db()
    assert (job.state, job.failure) == (State.FAILED, 'INTEGRITY_FAILED')
    assert not RenderArtifact.objects.filter(job=job).exists()
    assert client.get(job_url(job.issue_id) + f'{job.pk}/artifacts/magazine.pdf/').status_code == 404


def test_input_changed_before_launch_and_artifact_tampered_after_import(approved, storage, settings):
    settings.RENDER_USER_ACTIVE_LIMIT = 2
    _, first = submit(approved)
    client, second = submit(approved)

    def tamper_input(name, bundle, output, digest, image, changed, start):
        bundle.chmod(0o600)
        bundle.write_bytes(b'altered')
        start()
        pytest.fail('Tampered input reached renderer')

    process_next(storage, RUNNER, IMAGE, launch=tamper_input)
    first.refresh_from_db()
    assert (first.state, first.failure) == (State.FAILED, 'INTEGRITY_FAILED')
    process_next(storage, RUNNER, IMAGE, launch=fixture_renderer)
    second.refresh_from_db()
    artifact = attempt_path(second) / 'magazine.pdf'
    artifact.chmod(0o640)
    artifact.write_bytes(PDF[:-1] + b'X')
    path = job_url(second.issue_id) + f'{second.pk}/artifacts/magazine.pdf/'
    assert client.get(path).status_code == 409
    assert AuditEvent.objects.filter(action='render_job_artifact_unavailable', target_id=second.pk).exists()


def test_interruption_requires_operator_and_fences_old_worker(approved, storage, monkeypatch):
    client, first = submit(approved)
    _, second = submit(approved)

    def interrupted(name, bundle, output, digest, image, changed, start):
        start()
        changed('UNKNOWN')
        raise OSError('private diagnostic')

    assert process_next(storage, RUNNER, IMAGE, launch=interrupted) == first.pk
    first.refresh_from_db()
    assert first.state == State.RUNNING
    assert process_next(storage, RUNNER, IMAGE, launch=fixture_renderer) is None
    monkeypatch.setattr('editorial.render_worker.RECOVERY_AGE', timedelta())
    seen = []
    assert recover(storage, RUNNER, first.pk, reconcile=lambda name, image: seen.append((name, image)))
    assert seen == [('muk-render-' + first.attempt.hex, IMAGE)]
    assert not complete_job(first.pk, first.attempt, 'c' * 64, 5, [])
    body = client.get(job_url(first.issue_id) + f'{first.pk}/').json()
    assert body['state'] == State.FAILED and 'interrupted' in body['failure_message']
    assert 'private diagnostic' not in json.dumps(body)
    assert process_next(storage, RUNNER, IMAGE, launch=fixture_renderer) == second.pk
    assert AuditEvent.objects.filter(action='render_job_recovered', target_id=first.pk).exists()


@pytest.mark.skipif(not REAL_IMAGE, reason='requires the qualified isolated Linux Docker renderer')
@pytest.mark.parametrize('fault', ['crash', 'timeout'])
def test_actual_renderer_failure_cleans_exact_attempt(approved, storage, monkeypatch, fault):
    _, job = submit(approved)
    original = subprocess.run
    handled = []

    def inject(args, **options):
        if args[:2] == ['docker', 'wait']:
            handled.append(args[2])
            if fault == 'timeout':
                raise subprocess.TimeoutExpired(args, options['timeout'])
            original(['docker', 'kill', args[2]], check=True, capture_output=True)
        return original(args, **options)

    monkeypatch.setattr('isolated_renderer.subprocess.run', inject)
    assert process_next(storage, RUNNER, REAL_IMAGE) == job.pk
    job.refresh_from_db()
    assert handled and job.state == State.FAILED and job.failure == 'RENDER_FAILED'
    assert not RenderArtifact.objects.filter(job=job).exists() and not attempt_path(job).exists()
    running = original(['docker', 'ps', '-aq', '--filter', f'id={handled[0]}'], check=True, capture_output=True)
    assert not running.stdout.strip()


@pytest.mark.skipif(not REAL_IMAGE, reason='requires the qualified isolated Linux Docker renderer')
@pytest.mark.parametrize('overflow', [False, True], ids=['real-accepted', 'real-overflow'])
def test_gateway_real_isolated_render(approved, storage, overflow):
    editor, approver, issue_id, state, *rest = approved
    if overflow:
        # Make a new explicitly approved synthetic edition that exceeds fixed-page fit.
        Issue.objects.filter(pk=issue_id).update(picks_intro='oversized ' * 10000, version=F('version') + 1)
        editing, token = credentials(editor)
        approval, approval_token = credentials(approver)
        path = BASE + f'issues/{issue_id}/'
        submitted = review_action(editing, token, path, editing.get(path + 'review/').json(), 'submit')
        assert submitted.status_code == 200, submitted.content
        accepted = review_action(approval, approval_token, path, approval.get(path + 'review/').json(), 'approve', review_teasers=True)
        assert accepted.status_code == 200, accepted.content
        state = accepted.json()
    client, job = submit((editor, approver, issue_id, state, *rest))
    started = monotonic()
    assert process_next(storage, RUNNER, REAL_IMAGE) == job.pk
    render_seconds = monotonic() - started
    job.refresh_from_db()
    path = job_url(issue_id) + f'{job.pk}/'
    if overflow:
        assert (job.state, job.failure) == (State.FAILED, 'RENDER_FAILED')
        assert client.get(path + 'artifacts/magazine.pdf/').status_code == 404
    else:
        assert job.state == State.SUCCEEDED, job.failure
        assert 5 <= job.page_count <= 60
        started = monotonic()
        delivered = 0
        for name, prefix in [('magazine.pdf', b'%PDF-'), ('page-01.png', b'\x89PNG'), ('caption.txt', b'INTERNAL EDITORIAL PREVIEW')]:
            response, data = read_artifact(client, path + f'artifacts/{name}/')
            assert data.startswith(prefix) and response['X-Artifact-SHA256'] == sha256(data).hexdigest()
            delivered += len(data)
        print(f'Synthetic custody fixture: {job.page_count} pages rendered in {render_seconds:.2f}s. '
              f'Three verified downloads delivered {delivered} bytes in {monotonic() - started:.2f}s.')
