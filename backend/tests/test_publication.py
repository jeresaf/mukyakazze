from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from hashlib import sha256
from io import BytesIO
import json
import os
from threading import Barrier
from time import monotonic
from uuid import uuid4

import pytest
from django.db import IntegrityError, connections, transaction
from django.db.models import F
from django.test import Client
from django.utils import timezone

from accounts.models import User
from editorial.custody import CustodyConflict, change_lifecycle
from editorial.models import ArtifactReference, DistributionEvent, Issue, PublicationVersion, RenderJob
from editorial.publication import MAX_FILE_BYTES, PublicationConflict, State, change_recipient, quarantine_restored_publications, transition
from editorial.render_storage import attempt_path
from editorial.render_worker import process_next
from test_editorial import BASE, occurrences, review_action, staff, write  # noqa: F401
from test_magazine_compilation import approved  # noqa: F401
from test_render_gateway import (IMAGE, PDF, RUNNER, binding, credentials, fixture_renderer, job_url,
                                 read_artifact, storage, submit)  # noqa: F401

pytestmark = pytest.mark.django_db
RECEIPTS = '/api/v1/magazine-receipts/'
REAL_IMAGE = os.getenv('MUK_GATEWAY_REAL_RENDER_IMAGE')
EVIDENCE = {name: 'synthetic-' + name for name in ('media_rights', 'privacy', 'distribution_scope', 'release_evidence')}


@pytest.fixture(autouse=True)
def simulation(settings):
    settings.DEBUG = True
    settings.MAGAZINE_SIMULATION = True


def collection(issue_id):
    return BASE + f'issues/{issue_id}/publications/'


def confirmation(**values):
    return {'request_id': str(uuid4()), 'confirmed': True, 'reason': 'Synthetic publication decision', **values}


def checked(response, status=200):
    assert response.status_code == status, response.content
    return response.json()


def candidate(fixture, storage, *, real=False, pdf_bytes=None):
    editor, _, issue_id, editorial, *_ = fixture
    client, token = credentials(editor)
    path = collection(issue_id)
    submitted = checked(write(client, token, 'post', path + 'renders/', binding(editorial)), 202)
    options = {} if real else {'launch': fixture_renderer}
    if pdf_bytes is not None:
        from isolated_renderer import render_container

        def resized(*args, **kwargs):
            (render_container if real else fixture_renderer)(*args, **kwargs)
            resize_pdf(args[2] / 'artifacts', pdf_bytes)

        options = {'launch': resized}
    assert str(process_next(storage, RUNNER, REAL_IMAGE if real else IMAGE, **options)) == submitted['id']
    job = RenderJob.objects.get(pk=submitted['id'])
    assert job.state == RenderJob.State.SUCCEEDED, job.failure
    assert job.custody.manifest['render_purpose'] == 'CONTROLLED_PUBLICATION_CANDIDATE'
    return client, token, job


def prep(fixture, storage, **options):
    editor, token, job = candidate(fixture, storage, **options)
    path = collection(job.issue_id)
    edition = checked(write(editor, token, 'post', path, confirmation(custody_id=str(job.attempt))), 201)
    return editor, token, job, path + edition['id'] + '/'


def publish(fixture, storage, publisher=None, *, real=False, pdf_bytes=None):
    editor, token, job, path = prep(fixture, storage, real=real, pdf_bytes=pdf_bytes)
    if publisher is None:
        publisher = staff('Publisher')
    reviewer, csrf, _ = publisher
    checked(write(editor, token, 'post', path, confirmation(action='request', evidence=EVIDENCE)))
    checked(write(reviewer, csrf, 'post', path, confirmation(action='authorize')))
    edition = checked(write(reviewer, csrf, 'post', path, confirmation(action='release')))
    assert edition['state'] == State.RELEASED
    return job, path, edition, publisher


def grant_to(path, publisher, recipient):
    reviewer, csrf, _ = publisher
    return checked(write(reviewer, csrf, 'post', path + 'recipients/',
                         confirmation(account_id=str(recipient.pk), action='grant', days=7)))


def attachment(grant, name='magazine.pdf'):
    return f'{RECEIPTS}{grant["id"]}/artifacts/{name}/'


def test_roles_readiness_and_simulation_default(approved, storage, settings):
    settings.MAGAZINE_SIMULATION = False
    editor, token, job, path = prep(approved, storage)
    reviewer, csrf, publisher = staff('Publisher')
    admin, admin_token = credentials(approved[1])
    assert not publisher.has_perm('editorial.change_issue') and not publisher.has_perm('editorial.manage_artifact_custody')
    assert admin.get(path).status_code == 403
    assert reviewer.get(BASE + 'issues/').status_code == 403
    assert reviewer.get(job_url(job.issue_id)).status_code == 403
    assert editor.get(job_url(job.issue_id)).json()['count'] == 0
    assert editor.get(job_url(job.issue_id) + f'{job.pk}/artifacts/magazine.pdf/').status_code == 404
    assert editor.post(path, confirmation(action='request', evidence=EVIDENCE), content_type='application/json').status_code == 403
    assert write(editor, token, 'post', path, confirmation(action='request', evidence={})).status_code == 409
    assert write(editor, token, 'post', path, confirmation(action='request', evidence=EVIDENCE, confirmed=False)).status_code == 409
    checked(write(editor, token, 'post', path, confirmation(action='request', evidence=EVIDENCE)))
    assert write(admin, admin_token, 'post', path, confirmation(action='authorize')).status_code == 403
    assert write(editor, token, 'post', path, confirmation(action='authorize')).status_code == 403
    ready = checked(reviewer.get(path + 'readiness/'))
    assert ready['fixed_page_fit'] and ready['current_approval'] and ready['artifact_integrity']
    assert ready['evidence_references'] == EVIDENCE and not ready['simulation_enabled']
    checked(write(reviewer, csrf, 'post', path, confirmation(action='authorize')))
    assert write(reviewer, csrf, 'post', path, confirmation(action='release')).status_code == 409
    assert reviewer.get(RECEIPTS).status_code == 404


def test_group_permissions_do_not_override_independence(approved, storage):
    from django.contrib.auth.models import Group

    editor, token, _, path = prep(approved, storage)
    checked(write(editor, token, 'post', path, confirmation(action='request', evidence=EVIDENCE)))
    for actor in approved[:2]:
        actor.groups.add(Group.objects.get(name='Publisher'))
        client, csrf = credentials(actor)
        assert write(client, csrf, 'post', path, confirmation(action='authorize')).status_code == 403


def test_preview_cannot_be_registered_and_issued_provenance_is_immutable(approved, storage):
    _, preview = submit(approved)
    process_next(storage, RUNNER, IMAGE, launch=fixture_renderer)
    preview.refresh_from_db()
    editor, csrf = credentials(approved[0])
    assert write(editor, csrf, 'post', collection(preview.issue_id), confirmation(custody_id=str(preview.attempt))).status_code == 409
    _, _, job, _ = prep(approved, storage)
    version = PublicationVersion.objects.get(custody_id=job.attempt)
    assert ArtifactReference.objects.filter(version_id=job.attempt, reference_id=version.pk).exists()
    for mutate in (lambda: PublicationVersion.objects.filter(pk=version.pk).update(manifest_sha256='0'*64),
                   lambda: PublicationVersion.objects.filter(pk=version.pk).update(state=State.AUTHORIZED),
                   lambda: version.decisions.update(reason='Rewritten decision'),
                   lambda: ArtifactReference.objects.filter(reference_id=version.pk).delete()):
        with pytest.raises(IntegrityError), transaction.atomic():
            mutate()


@pytest.mark.parametrize('fault', ['editorial', 'reviewer', 'tampering', 'missing'])
def test_release_rechecks_revocation_and_bytes(approved, storage, fault):
    editor, token, job, path = prep(approved, storage)
    reviewer, csrf, actor = staff('Publisher')
    checked(write(editor, token, 'post', path, confirmation(action='request', evidence=EVIDENCE)))
    checked(write(reviewer, csrf, 'post', path, confirmation(action='authorize')))
    artifact = attempt_path(job) / 'magazine.pdf'
    if fault == 'editorial':
        Issue.objects.filter(pk=job.issue_id).update(version=F('version') + 1)
    elif fault == 'reviewer':
        User.objects.filter(pk=actor.pk).update(session_version=F('session_version') + 1)
        reviewer, csrf = credentials(actor)
    elif fault == 'missing':
        artifact.unlink()
    else:
        artifact.chmod(0o600)
        artifact.write_bytes(b'X' * len(PDF))
    assert write(reviewer, csrf, 'post', path, confirmation(action='release')).status_code == 409
    assert PublicationVersion.objects.get(custody_id=job.attempt).state == State.AUTHORIZED


def test_receipts_are_scoped_revocable_and_rate_limited(approved, storage, monkeypatch):
    job, path, edition, publisher = publish(approved, storage)
    recipient, _, account = staff('Collector')
    outsider, _, _ = staff('Verifier')
    receipt = grant_to(path, publisher, account)
    assert outsider.get(RECEIPTS).json()['count'] == 0
    assert outsider.get(attachment(receipt)).status_code == 404
    anonymous = Client().get(attachment(receipt))
    assert anonymous.status_code == 403 and anonymous['Cache-Control'] == 'no-store'
    assert recipient.get(attachment(receipt, 'caption.txt')).status_code == 404
    assert recipient.get(attachment(receipt, '%2e%2e%2fmagazine.pdf')).status_code == 404
    response, payload = read_artifact(recipient, attachment(receipt))
    assert payload == PDF and response['X-Publication-Version'] == edition['id']
    assert response['Cache-Control'] == 'private, no-store' and response['X-Artifact-SHA256'] == sha256(PDF).hexdigest()
    monkeypatch.setattr('editorial.publication.MAX_USER_ATTEMPTS', 1)
    assert recipient.get(attachment(receipt)).status_code == 429
    monkeypatch.setattr('editorial.publication.MAX_USER_ATTEMPTS', 12)
    monkeypatch.setattr('editorial.publication.MAX_GLOBAL_ATTEMPTS', 1)
    assert recipient.get(attachment(receipt)).status_code == 429
    reviewer, token, _ = publisher
    request = confirmation(account_id=str(account.pk), action='revoke')
    checked(write(reviewer, token, 'post', path + 'recipients/', request))
    checked(write(reviewer, token, 'post', path + 'recipients/', request))
    assert recipient.get(attachment(receipt)).status_code == 404
    assert DistributionEvent.objects.filter(action='revoke').count() == 1
    assert DistributionEvent.objects.filter(action='stream_started').count() == 1


def test_interrupted_and_stale_delivery_fail_closed(approved, storage, monkeypatch):
    _, path, _, publisher = publish(approved, storage)
    recipient, _, account = staff('Collector')
    receipt = grant_to(path, publisher, account)
    def interrupted(*args, **kwargs):
        raise OSError('Synthetic read interruption')
    monkeypatch.setattr('editorial.publication_api.open_download', interrupted)
    assert recipient.get(attachment(receipt)).status_code == 404
    assert DistributionEvent.objects.filter(action='attempt').count() == 1
    assert not DistributionEvent.objects.filter(action='stream_started').exists()
    User.objects.filter(pk=account.pk).update(session_version=F('session_version') + 1)
    fresh, _ = credentials(account)
    assert fresh.get(RECEIPTS).json()['count'] == 0
    assert fresh.get(attachment(receipt)).status_code == 404


def test_incomplete_bundle_and_withdrawal_after_copy_deny_delivery(approved, storage, monkeypatch):
    from editorial.custody import open_download

    job, path, _, publisher = publish(approved, storage)
    recipient, _, account = staff('Collector')
    receipt = grant_to(path, publisher, account)
    extra_file = attempt_path(job) / 'page-01.png'
    original = extra_file.with_suffix('.saved')
    extra_file.rename(original)
    assert recipient.get(attachment(receipt)).status_code == 404
    original.rename(extra_file)
    reviewer, token, _ = publisher

    def withdraw_after_copy(*args, **kwargs):
        data = open_download(*args, **kwargs)
        checked(write(reviewer, token, 'post', path, confirmation(action='withdraw')))
        return data

    monkeypatch.setattr('editorial.publication_api.open_download', withdraw_after_copy)
    assert recipient.get(attachment(receipt)).status_code == 404
    assert not DistributionEvent.objects.filter(action='stream_started').exists()


def test_version_expiry_and_withdrawal_block_delivery_and_protect_reference(approved, storage, settings, monkeypatch):
    settings.CUSTODY_RETENTION_DAYS = 1
    job, path, _, publisher = publish(approved, storage)
    recipient, _, account = staff('Collector')
    receipt = grant_to(path, publisher, account)
    now = timezone.now
    monkeypatch.setattr('editorial.custody.current_time', lambda: now() + timedelta(days=2))
    assert recipient.get(attachment(receipt)).status_code == 404
    admin = approved[1]
    withdrawn = change_lifecycle(job.pk, admin, operation='withdraw', revision=job.custody.revision,
                                 request_id=uuid4(), reason='Synthetic custody withdrawal')
    with pytest.raises(CustodyConflict):
        change_lifecycle(job.pk, admin, operation='schedule_delete', revision=withdrawn.revision,
                         request_id=uuid4(), reason='Synthetic deletion request')
    reviewer, csrf, _ = publisher
    checked(write(reviewer, csrf, 'post', path, confirmation(action='withdraw')))
    assert recipient.get(attachment(receipt)).status_code == 404
    assert ArtifactReference.objects.filter(version_id=job.attempt).exists()


def corrected(fixture):
    editor, approver, issue_id, _, *rest = fixture
    Issue.objects.filter(pk=issue_id).update(version=F('version') + 1)
    editing, token = credentials(editor)
    reviewing, csrf = credentials(approver)
    path = BASE + f'issues/{issue_id}/'
    checked(review_action(editing, token, path, checked(editing.get(path + 'review/')), 'submit'))
    state = checked(review_action(reviewing, csrf, path, checked(reviewing.get(path + 'review/')), 'approve', review_teasers=True))
    return (editor, approver, issue_id, state, *rest)


def test_correction_supersedes_previous_release_and_preserves_history(approved, storage):
    old, old_path, prior, publisher = publish(approved, storage)
    recipient, _, account = staff('Collector')
    old_grant = grant_to(old_path, publisher, account)
    new, new_path, replacement, _ = publish(corrected(approved), storage, publisher)
    assert replacement['supersedes_id'] == prior['id'] and replacement['decision_id'] != prior['decision_id']
    previous = PublicationVersion.objects.get(pk=prior['id'])
    assert previous.state == State.SUPERSEDED and previous.decisions.filter(action='supersede').exists()
    assert old.attempt != new.attempt and ArtifactReference.objects.filter(version_id=old.attempt).exists()
    assert recipient.get(attachment(old_grant)).status_code == 404
    assert read_artifact(recipient, attachment(grant_to(new_path, publisher, account)))[1] == PDF


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_concurrent_release_is_idempotent(approved, storage):
    editor, token, job, path = prep(approved, storage)
    reviewer, csrf, actor = staff('Publisher')
    checked(write(editor, token, 'post', path, confirmation(action='request', evidence=EVIDENCE)))
    checked(write(reviewer, csrf, 'post', path, confirmation(action='authorize')))
    version = PublicationVersion.objects.get(custody_id=job.attempt)
    key = uuid4()
    gate = Barrier(2)
    def release(_):
        try:
            gate.wait(timeout=30)
            return transition(job.issue_id, version.pk, actor, action='release', request_id=key,
                              reason='Synthetic concurrent release', evidence={}).state
        finally:
            connections.close_all()
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(release, range(2))) == [State.RELEASED, State.RELEASED]
    assert version.decisions.filter(action='release').count() == 1
    with pytest.raises(PublicationConflict):
        transition(job.issue_id, version.pk, actor, action='release', request_id=uuid4(), reason='Duplicate', evidence={})


def test_restore_quarantine_requires_reconciliation(approved, storage):
    _, path, _, publisher = publish(approved, storage)
    recipient, _, account = staff('Collector')
    receipt = grant_to(path, publisher, account)
    quarantine_restored_publications()
    assert recipient.get(attachment(receipt)).status_code == 404
    reviewer, csrf, _ = publisher
    assert write(reviewer, csrf, 'post', path, confirmation(action='reconcile')).status_code == 409
    checked(write(reviewer, csrf, 'post', path, confirmation(action='reconcile', evidence={'reconciliation': 'synthetic-log-reviewed'})))
    assert read_artifact(recipient, attachment(receipt))[1] == PDF


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_competing_authorizations_and_grants_commit_once(approved, storage):
    editor, token, job, path = prep(approved, storage)
    checked(write(editor, token, 'post', path, confirmation(action='request', evidence=EVIDENCE)))
    _, _, publisher = staff('Publisher')
    _, _, recipient = staff('Collector')
    version = PublicationVersion.objects.get(custody_id=job.attempt)

    def race(operation):
        gate = Barrier(2)

        def invoke(_):
            try:
                gate.wait(timeout=20)
                operation()
                return 'committed'
            except PublicationConflict:
                return 'conflict'
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(invoke, range(2))) == ['committed', 'conflict']

    def decide(action):
        return transition(job.issue_id, version.pk, publisher, action=action, request_id=uuid4(),
                          reason='Synthetic competing decision', evidence={})

    def grant():
        return change_recipient(job.issue_id, version.pk, publisher, account_id=recipient.pk,
                                action='grant', days=7, request_id=uuid4(), reason='Synthetic competing grant')

    race(lambda: decide('authorize'))
    decide('release')
    race(grant)
    assert version.decisions.filter(action='authorize').count() == 1
    assert version.recipients.count() == DistributionEvent.objects.filter(action='grant', grant__version=version).count() == 1


@pytest.mark.skipif(not REAL_IMAGE, reason='large transfer fixture runs in the isolated gateway workflow')
@pytest.mark.parametrize('extra_bytes', [0, 1])
def test_publication_exact_file_limit_and_one_byte_over(approved, storage, extra_bytes):
    from PIL import Image

    editor, _, issue_id, editorial, *_ = approved
    client, token = credentials(editor)
    path = collection(issue_id)
    job_id = checked(write(client, token, 'post', path + 'renders/', binding(editorial)), 202)['id']
    target_size = MAX_FILE_BYTES + extra_bytes
    pdf = BytesIO()
    Image.new('RGB', (64, 64), 'white').save(pdf, 'PDF')
    head, tail = pdf.getvalue().rsplit(b'startxref', 1)
    tail = b'startxref' + tail

    def launch(*args, **kwargs):
        fixture_renderer(*args, **kwargs)
        resize_pdf(args[2] / 'artifacts', target_size, head + tail)

    assert str(process_next(storage, RUNNER, IMAGE, launch=launch)) == job_id
    job = RenderJob.objects.get(pk=job_id)
    registered = write(client, token, 'post', path, confirmation(custody_id=str(job.attempt)))
    if extra_bytes:
        assert registered.status_code == 409 and not PublicationVersion.objects.filter(custody_id=job.attempt).exists()
        return
    version = path + checked(registered, 201)['id'] + '/'
    checked(write(client, token, 'post', version, confirmation(action='request', evidence=EVIDENCE)))
    publisher = staff('Publisher')
    reviewer, csrf, _ = publisher
    checked(write(reviewer, csrf, 'post', version, confirmation(action='authorize')))
    checked(write(reviewer, csrf, 'post', version, confirmation(action='release')))
    recipient, _, account = staff('Collector')
    grant = grant_to(version, publisher, account)
    started = monotonic()
    _, content = read_artifact(recipient, attachment(grant))
    assert len(content) == target_size and sha256(content).hexdigest() == job.artifacts.get(name='magazine.pdf').sha256
    print(f'Synthetic exact-cap publication verified {target_size} bytes in {monotonic() - started:.3f}s')


def resize_pdf(destination, target_size, source=None):
    """Pad a disposable renderer output before it enters custody."""
    pdf = destination / 'magazine.pdf'
    source = pdf.read_bytes() if source is None else source
    head, tail = source.rsplit(b'startxref', 1)
    tail = b'startxref' + tail
    remaining = target_size - len(head) - len(tail)
    assert remaining >= 0
    digest = sha256()
    with pdf.open('wb') as stream:
        stream.write(head)
        digest.update(head)
        while remaining:
            size = min(remaining, 4096)
            block = b'%' + b' ' * (size - 2) + b'\n' if size > 1 else b'\n'
            stream.write(block)
            digest.update(block)
            remaining -= size
        stream.write(tail)
        digest.update(tail)
    manifest = destination / 'manifest.json'
    description = json.loads(manifest.read_text())
    next(file for file in description['files'] if file['path'] == 'magazine.pdf').update(
        size_bytes=target_size, sha256=digest.hexdigest())
    manifest.write_text(json.dumps(description))


@pytest.mark.skipif(not REAL_IMAGE, reason='requires the isolated Chromium renderer image')
def test_actual_isolated_render_to_released_receipt(approved, storage):
    job, path, _, publisher = publish(approved, storage, real=True)
    recipient, _, account = staff('Collector')
    receipt = grant_to(path, publisher, account)
    for name, signature in [('magazine.pdf', b'%PDF-'), ('page-01.png', b'\x89PNG')]:
        headers, payload = read_artifact(recipient, attachment(receipt, name))
        assert payload.startswith(signature) and headers['X-Artifact-SHA256'] == sha256(payload).hexdigest()
    assert job.custody.manifest['render_purpose'] == 'CONTROLLED_PUBLICATION_CANDIDATE'
