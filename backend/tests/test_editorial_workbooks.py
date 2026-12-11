from concurrent.futures import ThreadPoolExecutor
from datetime import date
from io import BytesIO
from threading import Barrier

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connections
from openpyxl import load_workbook

from accounts.models import AuditEvent
from editorial.models import Issue
from test_events import staff
from test_editorial import occurrences  # reused editorial roster fixtures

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
def test_roster_and_grid_reconcile_current_occurrence(occurrences):
    client, csrf, _ = staff('Editor', 'editorial-roster')
    row = occurrences[0]

    def fill(book):
        book['Issue']['E2'] = row.editorial_date.isoformat()
        book['Issue']['F2'] = True
        book['Roster'].append([str(row.pk), row.version, 1, 'Invented pick', False, True])
        book['Grid'].append([str(row.pk), row.version, 2])

    content = payload(client, fill)
    preview = upload(client, csrf, content)
    assert preview.status_code == 200 and preview.json()['can_commit'], preview.content
    committed = upload(client, csrf, content, 'commit', token=preview.json()['token'], confirm='yes')
    assert committed.status_code == 201, committed.content
    issue = Issue.objects.get()
    assert issue.entries.get().occurrence_id == row.pk
    assert issue.entries.get().rank == 1
    assert issue.grid_configuration['entries'] == [
        {'occurrence_id': str(row.pk), 'occurrence_version': row.version, 'span': 2},
    ]
    row.refresh_from_db()
    assert row.status == 'VERIFIED' and row.version == 1


@pytest.mark.django_db(transaction=True)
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
