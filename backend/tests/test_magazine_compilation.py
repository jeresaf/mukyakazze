from django.core.exceptions import PermissionDenied
from django.contrib.auth.models import AnonymousUser
import pytest
from accounts.models import AuditEvent
from catalog.models import MediaAsset
from editorial.compilation import compile_snapshot
from editorial.snapshot_contract import SnapshotConflict, canonical_bytes
from editorial.models import Issue
from test_editorial import (occurrences, ready_issue, staff, write, review_action,
                            teaser_payload)

pytestmark = pytest.mark.django_db


def compile_for(user, issue_id, state, **changes):
    args = dict(actor=user, issue_id=issue_id, expected_version=state['version'],
                fingerprint=state['fingerprint'], decision_id=state['decision_id'])
    return compile_snapshot(**{**args, **changes})


@pytest.fixture
def approved(occurrences):
    c, t, editor, path, state, rows, cover = ready_issue(occurrences)
    response = write(c, t, 'put', path+'teasers/', {
        'expected_version': state['version'], 'entries': [teaser_payload(source='PRIVATE_SOURCE_SENTINEL')]})
    assert response.status_code == 200, response.content
    state = c.get(path+'review/').json()
    admin, token, approver = staff('Administrator')
    response = review_action(c, t, path, state, 'submit')
    assert response.status_code == 200, response.content
    state = admin.get(path+'review/').json()
    response = review_action(admin, token, path, state, 'approve', review_teasers=True)
    assert response.status_code == 200, response.content
    return editor, approver, Issue.objects.get().pk, response.json(), rows, cover


def test_compiles_repeatable_internal_snapshot_without_mutation(approved):
    editor, approver, issue_id, state, rows, cover = approved
    before = AuditEvent.objects.count()
    a = compile_for(editor, issue_id, state)
    b = compile_for(approver, issue_id, state)
    assert a == b
    doc = a['snapshot']
    assert doc['purpose'] == 'INTERNAL_EDITORIAL_PREVIEW'
    assert doc['issue']['timezone'] == 'Africa/Kampala'
    assert len(doc['events']) == len(doc['picks']['occurrence_ids']) == 7
    assert doc['picks']['occurrence_ids'] == [str(row.pk) for row in rows]
    assert doc['night_grid']['placements']
    assert doc['coming_up'][0]['verification_status'] == 'UNVERIFIED_EDITORIAL_TEASER'
    assert len(doc['media']) == 2
    assert next(x for x in doc['media'] if x['id'] == cover)['sha256'] == MediaAsset.objects.get(pk=cover).sha256
    assert b'PRIVATE_SOURCE_SENTINEL' not in canonical_bytes(doc)
    assert b'example.test' not in canonical_bytes(doc['approval'])
    assert AuditEvent.objects.count() == before
    assert Issue.objects.get(pk=issue_id).version == state['version']


@pytest.mark.parametrize('change', [{'expected_version': 0}, {'fingerprint': '0'*64}, {'decision_id': None}])
def test_wrong_approval_binding_rejected(approved, change):
    editor, _, issue_id, state, _, _ = approved
    with pytest.raises(SnapshotConflict):
        compile_for(editor, issue_id, state, **change)


def test_archived_media_invalidates_compilation(approved):
    editor, _, issue_id, state, _, cover = approved
    MediaAsset.objects.filter(pk=cover).update(is_active=False, version=2)
    with pytest.raises(SnapshotConflict):
        compile_for(editor, issue_id, state)


@pytest.mark.parametrize('role', ['Collector', 'Verifier', 'Publisher'])
def test_non_editorial_roles_rejected(approved, role):
    _, _, issue_id, state, _, _ = approved
    _, _, other = staff(role)
    with pytest.raises(PermissionDenied):
        compile_for(other, issue_id, state)


def test_anonymous_rejected(approved):
    _, _, issue_id, state, _, _ = approved
    with pytest.raises(PermissionDenied):
        compile_for(AnonymousUser(), issue_id, state)


def test_ready_but_unapproved_issue_rejected(occurrences):
    c, t, editor, path, state, rows, cover = ready_issue(occurrences)
    assert state['ready'] and state['state'] == 'DRAFT'
    with pytest.raises(SnapshotConflict):
        compile_for(editor, Issue.objects.get().pk, state)
