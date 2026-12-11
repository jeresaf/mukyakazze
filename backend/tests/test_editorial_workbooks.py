from concurrent.futures import ThreadPoolExecutor
from datetime import date
from io import BytesIO
from threading import Barrier

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, connections
from openpyxl import load_workbook

from accounts.models import AuditEvent
from editorial.models import Issue, IssueEvent
from test_events import staff
from test_editorial import occurrences, ready_issue, review_action

URL = '/api/v1/admin/issues/workbook/'


def payload(client, alter=lambda book: None):
    template = client.get(URL)
    assert template.status_code == 200
    book = load_workbook(BytesIO(template.content))
    book['Issue']['C2'] = 720
    book['Issue']['D2'] = '2026-12-10'
    book['Issue']['E2'] = '2026-12-11'
    book['Cover']['B2'] = 'Invented weekly issue'
    alter(book)
    result = BytesIO()
    book.save(result)
    return result.getvalue()


def upload(client, csrf, content, mode='preview', **fields):
    return client.post(URL, {'mode': mode, 'file': SimpleUploadedFile('editorial.xlsx', content), **fields},
                       HTTP_X_CSRFTOKEN=csrf)


@pytest.mark.django_db
def test_editorial_replay_export_and_stale_version():
    client, csrf, _ = staff('Editor', 'editorial-workbook')
    data = payload(client, lambda book: setattr(book['Feature']['A2'], 'value', 'Invented feature'))
    preview = upload(client, csrf, data)
    assert preview.status_code == 200 and preview.json()['can_commit'], preview.content
    assert not Issue.objects.exists()
    confirm = {'token': preview.json()['token'], 'confirm': 'yes'}
    result = upload(client, csrf, data, 'commit', **confirm)
    assert result.status_code == 201, result.content
    issue = Issue.objects.get()
    assert (issue.week_start, issue.feature_title, issue.version, issue.grid_configuration) == (
        date(2026, 12, 10), 'Invented feature', 1, {},
    )
    replay = upload(client, csrf, data, 'commit', **confirm)
    assert replay.status_code == 200 and replay.json()['replayed']
    assert AuditEvent.objects.filter(action='issue_workbook_imported', target_id=issue.pk).count() == 1
    exported = client.get(URL, {'issue': issue.pk}).content
    preview = upload(client, csrf, exported)
    assert preview.status_code == 200 and preview.json()['can_commit'], preview.content
    Issue.objects.filter(pk=issue.pk).update(version=2)
    result = upload(client, csrf, exported, 'commit', token=preview.json()['token'], confirm='yes')
    assert result.status_code == 409 and 'no longer matches' in str(result.json())
    assert Issue.objects.get().version == 2


@pytest.mark.django_db
def test_invalid_editorial_input_and_permissions():
    client, csrf, _ = staff('Editor', 'editorial-validates')
    other, other_csrf, _ = staff('Collector', 'editorial-denied')
    valid = payload(client)
    assert upload(other, other_csrf, valid).status_code == 403
    assert upload(client, csrf, b'not a workbook').status_code == 400
    formula = payload(client, lambda book: setattr(book['Cover']['B2'], 'value', '=1+1'))
    assert upload(client, csrf, formula).status_code == 400
    external = payload(client, lambda book: setattr(book['Cover']['B2'], 'hyperlink', 'https://example.test/'))
    assert upload(client, csrf, external).status_code == 400
    bad_roster = payload(client, lambda book: book['Roster'].append([
        '00000000-0000-0000-0000-000000000001', 1, 1, 'Invented review', False, False,
    ]))
    checked = upload(client, csrf, bad_roster)
    assert checked.status_code == 200 and not checked.json()['can_commit']
    assert checked.json()['checks'][0]['sheet'] == 'Roster'
    assert not Issue.objects.exists()


@pytest.mark.django_db
def test_roster_and_grid_reconcile_current_occurrence(occurrences, monkeypatch):
    client, csrf, _ = staff('Editor', 'editorial-roster')
    row, later = occurrences[:2]

    def fill(book, later_rank=2):
        book['Issue']['E2'] = row.editorial_date.isoformat()
        book['Issue']['F2'] = True
        book['Roster'].append([str(later.pk), later.version, later_rank, 'Second pick', False, False])
        book['Roster'].append([str(row.pk), row.version, 1, 'Invented pick', False, True])
        book['Grid'].append([str(row.pk), row.version, 2])

    duplicate = upload(client, csrf, payload(client, lambda book: fill(book, later_rank=1)))
    assert duplicate.status_code == 200 and not duplicate.json()['can_commit']
    assert any(check['sheet'] == 'Roster' and check['row'] == 3 and 'Duplicate' in check['message']
               for check in duplicate.json()['checks'])
    content = payload(client, fill)
    preview = upload(client, csrf, content)
    assert preview.status_code == 200 and preview.json()['can_commit'], preview.content
    assert [item['rank'] for item in preview.json()['selections']] == [2, 1]

    def fail_insert(*args, **kwargs):
        raise IntegrityError('Invented interruption before roster insert')

    with monkeypatch.context() as failure:
        failure.setattr(IssueEvent.objects, 'bulk_create', fail_insert)
        with pytest.raises(IntegrityError, match='Invented interruption'):
            upload(client, csrf, content, 'commit', token=preview.json()['token'], confirm='yes')
    assert not Issue.objects.exists()
    assert not AuditEvent.objects.filter(action='issue_workbook_imported').exists()

    committed = upload(client, csrf, content, 'commit', token=preview.json()['token'], confirm='yes')
    assert committed.status_code == 201, committed.content
    issue = Issue.objects.get()
    assert list(issue.entries.values_list('occurrence_id', 'rank')) == [(row.pk, 1), (later.pk, 2)]
    exported = load_workbook(BytesIO(client.get(URL, {'issue': issue.pk}).content))
    assert list(exported['Roster'].values)[1:] == [
        (str(row.pk), row.version, 1, 'Invented pick', False, True),
        (str(later.pk), later.version, 2, 'Second pick', False, False),
    ]
    exported.close()
    assert issue.grid_configuration['entries'] == [
        {'occurrence_id': str(row.pk), 'occurrence_version': row.version, 'span': 2},
    ]
    row.refresh_from_db()
    assert row.status == 'VERIFIED' and row.version == 1


@pytest.mark.django_db
def test_workbook_importer_requires_an_independent_approver(occurrences):
    editor, editor_csrf, _, path, state, _, _ = ready_issue(occurrences)
    importer, importer_csrf, importer_user = staff('Administrator', 'workbook-approval-importer')
    approver, approver_csrf, _ = staff('Administrator', 'workbook-independent-approver')
    issue = Issue.objects.get()
    exported = importer.get(URL, {'issue': issue.pk}).content
    preview = upload(importer, importer_csrf, exported)
    assert preview.status_code == 200 and preview.json()['can_commit'], preview.content
    result = upload(importer, importer_csrf, exported, 'commit', token=preview.json()['token'], confirm='yes')
    assert result.status_code == 201, result.content
    assert AuditEvent.objects.filter(actor=importer_user, target_id=issue.pk, action='issue_workbook_imported').exists()
    current = editor.get(path + 'review/').json()
    assert current['version'] == state['version'] + 1 and current['ready']
    submitted = review_action(editor, editor_csrf, path, current, 'submit')
    assert submitted.status_code == 200, submitted.content
    assert review_action(importer, importer_csrf, path, submitted.json(), 'approve').status_code == 403
    independently_reviewed = approver.get(path + 'review/').json()
    assert review_action(approver, approver_csrf, path, independently_reviewed, 'approve').status_code == 200


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_editorial_competing_workbooks_commit_once():
    first, first_csrf, _ = staff('Editor', 'workbook-concurrent-first')
    second, second_csrf, _ = staff('Editor', 'workbook-concurrent-second')
    barrier = Barrier(2, timeout=10)
    candidates = []
    for client, csrf, title in ((first, first_csrf, 'First draft'), (second, second_csrf, 'Second draft')):
        data = payload(client, lambda book: setattr(book['Cover']['B2'], 'value', title))
        preview = upload(client, csrf, data)
        assert preview.status_code == 200 and preview.json()['can_commit'], preview.content
        candidates.append((client, csrf, data, preview.json()['token']))

    def commit(candidate):
        client, csrf, data, token = candidate
        try:
            barrier.wait()
            result = upload(client, csrf, data, 'commit', token=token, confirm='yes')
            return result.status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(commit, candidates)) == [201, 409]
    issue = Issue.objects.get()
    assert issue.version == 1
    assert AuditEvent.objects.filter(action='issue_workbook_imported', target_id=issue.pk).count() == 1
