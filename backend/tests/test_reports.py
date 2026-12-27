from datetime import timedelta
from io import BytesIO
from unittest.mock import patch
import pytest
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from openpyxl import load_workbook
from events.models import Verification
from test_editorial import staff, issue, roster, entry, occurrences

pytestmark = pytest.mark.django_db
URL = '/api/v1/admin/reports/'
PERIOD = '?from=2026-12-10&to=2026-12-16'


@pytest.mark.parametrize('role', ['Collector', 'Verifier', 'Publisher'])
def test_reports_restricted(role):
    c, _, _ = staff(role)
    assert c.get(URL+PERIOD).status_code == 403
    assert c.get(URL+'export/'+PERIOD).status_code == 403


def test_reports_anonymous():
    assert Client().get(URL+PERIOD).status_code == 403
    assert Client().get(URL+'export/'+PERIOD).status_code == 403


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_report_formats_after_snapshot_transaction():
    from events import reports

    client, _, _ = staff('Editor')
    original = reports.breakdown

    def check_transaction(*args):
        assert not connection.in_atomic_block
        return original(*args)

    with patch.object(reports, 'breakdown', side_effect=check_transaction) as breakdown:
        response = client.get(URL + PERIOD)
    assert response.status_code == 200
    assert breakdown.call_count == 3


def test_cohort_counts_and_editor_privacy(occurrences):
    c,t,_ = staff('Editor')
    i=issue(c,t)
    assert roster(c,t,i,[entry(occurrences[0],rank=1,why_go='Example',paid_feature=True)]).status_code==200
    r=c.get(URL+PERIOD); assert r.status_code==200,r.content
    d=r.json(); assert d['active']==3 and d['cancelled']==1
    assert dict((x['label'],x['count']) for x in d['by_status'])['VERIFIED']==2
    assert sum(x['count'] for x in d['categories'])==3
    assert sum(x['count'] for x in d['venues'])==3
    assert sum(x['count'] for x in d['areas'])==3
    assert d['staff'] is None
    assert d['issues'][0]['picks']==1 and d['issues'][0]['paid_disclosures']==1
    assert d['issues'][0]['state']=='DRAFT' and not d['issues'][0]['ready']
    assert c.get(URL+'export/'+PERIOD).status_code==200


def test_staff_and_verification_timing(occurrences):
    c,_,u=staff('Administrator'); row=occurrences[0]
    row.assigned_reviewer=u; row.save(update_fields=['assigned_reviewer'])
    now=timezone.now()
    with patch('django.utils.timezone.now', return_value=now-timedelta(hours=2)):
        Verification.objects.create(occurrence=row,actor=row.event.created_by,action='submit',reason='Test',version=2)
    with patch('django.utils.timezone.now', return_value=now):
        Verification.objects.create(occurrence=row,actor=u,action='verify',reason='Test',version=3)
    d=c.get(URL+PERIOD).json(); assert d['verification']['completed_cycles']==1 and d['verification']['mean_hours']==2
    owner=next(x for x in d['staff'] if x['id']==str(row.event.created_by_id))
    admin=next(x for x in d['staff'] if x['id']==str(u.pk))
    assert owner['creator_occurrences']==3 and admin['verify_actions']==1 and admin['review_assignments']==1
    assert 'email' not in admin and 'evidence' not in str(d)


def test_invalid_dates_and_empty():
    c,_,_=staff('Editor')
    for query in ['?from=no&to=2026-12-10','?from=2026-12-17&to=2026-12-10','?from=2025-01-01&to=2026-12-10','?from=2026-12-10&from=2026-12-11&to=2026-12-16','?unexpected=1']:
        assert c.get(URL+query).status_code==400
    d=c.get(URL+PERIOD).json(); assert d['active']==d['cancelled']==0 and d['verification']['mean_hours'] is None


def test_export_safe_text_and_scope(occurrences):
    c,_,_=staff('Editor'); venue=occurrences[0].venue; venue.name='=1+1'; venue.save(update_fields=['name'])
    r=c.get(URL+'export/'+PERIOD); assert r.status_code==200,r.content
    assert r['Cache-Control']=='no-store'
    wb=load_workbook(BytesIO(r.content)); assert 'Staff' not in wb.sheetnames
    assert wb['Venues']['A2'].value.startswith('=1+1') and wb['Venues']['A2'].data_type=='s'
    assert all(cell.data_type!='f' for sheet in wb for row in sheet for cell in row)
    assert wb['Summary']['B4'].value==3


def test_grouped_report_preserves_counts_and_staff(occurrences):
    from events.models import Occurrence
    c,_,u=staff('Administrator'); source=occurrences[0]
    # Multiple identical report dimensions must count each occurrence, not
    # each group. Cancellation and missing catalogue data remain separate.
    Occurrence.objects.bulk_create([
        Occurrence(event=source.event, venue=source.venue, editorial_date=source.editorial_date,
                   starts_at=source.starts_at, status='VERIFIED', submitted_by=source.submitted_by,
                   assigned_reviewer=u, is_cancelled=cancelled)
        for cancelled in [False]*12+[True]*3
    ])
    Occurrence.objects.create(event=source.event, editorial_date=source.editorial_date)
    r=c.get(URL+PERIOD); assert r.status_code==200,r.content
    d=r.json(); assert d['active']==16 and d['cancelled']==4
    assert dict((x['label'],x['count']) for x in d['by_status'])['VERIFIED']==14
    assert sum(x['count'] for x in d['categories'])==16
    assert sum(x['count'] for x in d['venues'])==16
    assert next(x for x in d['venues'] if x['id'] is None)['count']==1
    assert next(x for x in d['staff'] if x['id']==str(u.pk))['review_assignments']==12
    assert next(x for x in d['staff'] if x['id']==str(source.event.created_by_id))['creator_occurrences']==16


def test_grouped_report_limit_applies_to_occurrences_not_groups(occurrences):
    from events.models import Occurrence
    c,_,_=staff('Editor'); source=occurrences[0]
    existing = Occurrence.objects.filter(editorial_date__range=('2026-12-10', '2026-12-16')).count()
    Occurrence.objects.bulk_create([
        Occurrence(event=source.event, editorial_date=source.editorial_date)
        for _ in range(5000 - existing)
    ], batch_size=500)
    accepted = c.get(URL + PERIOD)
    assert accepted.status_code == 200, accepted.content
    data = accepted.json()
    assert data['active'] + data['cancelled'] == 5000
    Occurrence.objects.create(event=source.event, editorial_date=source.editorial_date)
    with CaptureQueriesContext(connection) as queries:
        r = c.get(URL + PERIOD)
    assert r.status_code == 400, r.content
    assert '5000 occurrences' in str(r.json())
    reads = [q['sql'] for q in queries if 'events_occurrence' in q['sql']]
    assert any('LIMIT 5001' in sql for sql in reads)
    assert not any('GROUP BY' in sql for sql in reads)


def test_empty_occurrence_cohort_still_reports_issues():
    editor, token, _ = staff('Editor')
    edition = issue(editor, token)
    response = editor.get(URL + PERIOD)
    assert response.status_code == 200, response.content
    report = response.json()
    assert report['active'] == report['cancelled'] == 0
    assert report['by_date'] == []
    assert [row['number'] for row in report['issues']] == [edition['number']]


@pytest.mark.parametrize('role', ['Editor', 'Administrator'])
def test_export_reconciles_editorial_dates_and_disclosures(occurrences, role):
    editor, token, _ = staff('Editor')
    edition = issue(editor, token)
    assert roster(editor, token, edition, [
        entry(occurrences[0], rank=1, why_go='Live set', paid_feature=True),
        entry(occurrences[1]),
    ]).status_code == 200
    reader = editor if role == 'Editor' else staff(role)[0]
    report = reader.get(URL + PERIOD).json()
    download = reader.get(URL + 'export/' + PERIOD)
    assert download.status_code == 200
    book = load_workbook(BytesIO(download.content), read_only=True)
    summary = dict(book['Summary'].values)
    assert summary['Active occurrences'] == report['active'] == 3
    assert summary['Cancelled occurrences'] == report['cancelled'] == 1
    dates = [('2026-12-10', 1), ('2026-12-12', 1), ('2026-12-16', 1)]
    assert list(book['Dates'].values)[1:] == dates
    assert [(r['label'], r['count']) for r in report['by_date']] == dates
    for sheet, key in [('Statuses', 'by_status'), ('Categories', 'categories'),
                       ('Venues', 'venues'), ('Areas', 'areas')]:
        rows = list(book[sheet].values)[1:]
        assert rows == [(r['label'], r['count']) for r in report[key]]
        assert sum(count for _, count in rows) == 3
    headings, row = book['Issues'].values
    exported = dict(zip(headings, row, strict=True))
    for key, expected in [('selected', 2), ('picks', 1), ('paid_disclosures', 1)]:
        assert exported[key] == report['issues'][0][key] == expected
    assert ('Staff' in book.sheetnames) == (role == 'Administrator')
    book.close()


def test_large_venue_export_preserves_all_groups_and_literal_labels():
    from events.reports import report_workbook

    labels = ['=1+1', '#REF!', 'Kampala\x01 Central', '\ufffe=2+2\uffff'] + [f'Location {i}' for i in range(4996)]
    report = {
        'from': '2026-12-10', 'to': '2026-12-16', 'active': 5000, 'cancelled': 0,
        'verification': {'completed_cycles': 0, 'mean_hours': None, 'actions': []},
        'by_status': [], 'categories': [], 'areas': [], 'by_date': [],
        'venues': [{'label': label, 'count': 1} for label in labels],
        'issues': None, 'staff': None,
    }
    book = load_workbook(BytesIO(report_workbook(report)), data_only=False)
    sheet = book['Venues']
    assert sheet.freeze_panes == 'A2'
    assert sheet.auto_filter.ref == 'A1:B5001'
    assert 'Staff' not in book.sheetnames and 'Issues' not in book.sheetnames
    for (name, count), label in zip(sheet.iter_rows(min_row=2), labels, strict=True):
        assert name.data_type == 's' and name.value == label.replace('\x01', '').replace('\ufffe', '').replace('\uffff', '')
        assert count.data_type == 'n' and count.value == 1
    book.close()


@pytest.mark.parametrize('role', ['Editor', 'Administrator'])
def test_review_history_reconciles_repeated_cycles_and_exclusions(occurrences, role):
    reader, _, reviewer = staff(role)
    first, second, outside, cancelled, draft = occurrences
    now = timezone.now()

    def history(row, actions):
        for version, (hours, action) in enumerate(actions, start=2):
            actor = row.event.created_by if action == 'submit' else reviewer
            with patch('django.utils.timezone.now', return_value=now + timedelta(hours=hours)):
                Verification.objects.create(occurrence=row, actor=actor, action=action,
                                            reason='Private review detail', version=version)

    history(first, [(0, 'submit'), (1, 'review'), (2, 'verify'), (3, 'reopen'),
                    (4, 'submit'), (8, 'verify')])
    history(second, [(0, 'submit'), (1, 'return'), (2, 'submit'), (3, 'reject')])
    history(draft, [(0, 'submit')])
    for excluded in (outside, cancelled):
        history(excluded, [(0, 'submit'), (20, 'verify')])

    report = reader.get(URL + PERIOD).json()
    book = load_workbook(BytesIO(reader.get(URL + 'export/' + PERIOD).content))
    summary = dict(book['Summary'].values)
    expected = {'submit': 5, 'review': 1, 'verify': 2, 'return': 1, 'reject': 1, 'reopen': 1}
    verification = report['verification']
    assert {r['label']: r['count'] for r in verification['actions']} == expected
    assert dict(list(book['Review actions'].values)[1:]) == expected
    assert summary['Verified cycles'] == verification['completed_cycles'] == 2
    assert summary['Mean hours, submit to verify'] == verification['mean_hours'] == 3
    assert 'Private review detail' not in str(report)
    assert all(cell.value != 'Private review detail' for sheet in book for row in sheet for cell in row)
    if role == 'Administrator':
        headings, *rows = book['Staff'].values
        exported = [dict(zip(headings, row, strict=True)) for row in rows]
        assert exported == report['staff']
        assert next(r for r in exported if r['id'] == str(reviewer.pk))['verify_actions'] == 2
    else:
        assert report['staff'] is None and 'Staff' not in book.sheetnames
    book.close()


def test_issue_report_batches_inputs_without_changing_revision_order(occurrences):
    from catalog.models import MediaAsset
    from editorial import readiness
    from editorial.models import Issue
    from events.models import EventAttachment, Price

    editor, token, _ = staff('Editor')
    edition = issue(editor, token)
    first, second = occurrences[:2]
    assert roster(editor, token, edition, [entry(first), entry(second)]).status_code == 200
    Price.objects.create(occurrence=first, tier='Balcony', kind='PAID', amount_ugx=35000)
    Price.objects.create(occurrence=second, tier='VIP', kind='FREE', amount_ugx=0)
    for index, (row, position) in enumerate([(first, 2), (second, 1), (first, 1)]):
        asset = MediaAsset.objects.create(name=f'Synthetic photo {index}', kind='photo',
                                          mime_type='image/png', width=1, height=1,
                                          size_bytes=1, content=b'x', sha256='a' * 64)
        EventAttachment.objects.create(occurrence=row, asset=asset, position=position)

    queries = []

    def observe(execute, sql, params, many, context):
        queries.append(sql)
        return execute(sql, params, many, context)

    with connection.execute_wrapper(observe), patch.object(readiness, 'digest', wraps=readiness.digest) as digest:
        report = editor.get(URL + PERIOD)
    assert report.status_code == 200
    assert report.json()['issues'][0]['selected'] == 2
    payload = digest.call_args.args[0]
    entries = Issue.objects.get(pk=edition['id']).entries.order_by('occurrence_id')
    for record, item in zip(payload['entries'], entries, strict=True):
        row = item.occurrence
        assert record['occurrence'] == str(row.pk)
        assert record['prices'] == list(row.prices.order_by('tier', 'pk').values(
            'tier', 'kind', 'amount_ugx', 'note', 'ticket_url'))
        assert record['media'] == [readiness.fingerprint_ref(a.asset)
                                   for a in row.attachments.order_by('position')]
    original = readiness.digest(payload)
    assert readiness.readiness(entries.first().issue)[1] == original
    Price.objects.filter(occurrence=first, tier='Balcony').update(amount_ugx=45000)
    assert readiness.readiness(entries.first().issue)[1] != original
    assert sum('FROM "events_eventattachment"' in sql for sql in queries) == 2
    assert sum('FROM "events_price"' in sql for sql in queries) == 1


def test_staff_export_separates_same_name_assignments_and_excludes_inactive_rows(occurrences):
    admin, _, _ = staff('Administrator')
    editor, _, _ = staff('Editor')
    _, _, collector = staff('Collector')
    _, _, reviewer = staff('Verifier')
    owner = occurrences[0].event.created_by
    label = '=SyntheticTeam'
    for person in (owner, collector, reviewer):
        person.display_name = label
        person.save(update_fields=['display_name'])

    # The cancelled and out-of-period rows carry both assignments too.
    for row in occurrences:
        row.assigned_collector = collector
        if row != occurrences[1]:
            row.assigned_reviewer = reviewer
        row.save(update_fields=['assigned_collector', 'assigned_reviewer'])

    columns = ('id', 'label', 'creator_occurrences', 'current_submissions',
               'collection_assignments', 'review_assignments', 'verify_actions')
    expected = {
        str(owner.pk): (label, 3, 3, 0, 0, 0),
        str(collector.pk): (label, 0, 0, 3, 0, 0),
        str(reviewer.pk): (label, 0, 0, 0, 2, 0),
    }
    for client in (admin, editor):
        response = client.get(URL + PERIOD)
        export = client.get(URL + 'export/' + PERIOD)
        assert response.status_code == export.status_code == 200
        report = response.json()
        book = load_workbook(BytesIO(export.content), data_only=False)
        try:
            if client is editor:
                assert report['staff'] is None and 'Staff' not in book.sheetnames
                assert all(label not in str(cell.value) for sheet in book
                           for row in sheet for cell in row)
                continue
            staff_rows = report['staff']
            assert len(staff_rows) == len(expected)
            assert {row['id']: tuple(row[key] for key in columns[1:])
                    for row in staff_rows} == expected
            header, *rows = book['Staff'].values
            assert header == columns and len(rows) == len(expected)
            assert {row[0]: row[1:] for row in rows} == expected
            for row in book['Staff'].iter_rows(min_row=2):
                assert row[1].data_type == 's'
                assert all(cell.data_type == 'n' for cell in row[2:])
        finally:
            book.close()


def test_issue_report_reuses_readiness_rows_and_omits_review_history(occurrences):
    from accounts.models import AuditEvent
    from editorial.models import Issue, IssueEvent
    from editorial.readiness import review_state

    editor, token, author = staff('Editor')
    edition = issue(editor, token)
    assert roster(editor, token, edition, [
        entry(occurrences[0], rank=1, why_go='Live set'), entry(occurrences[1], paid_feature=True),
    ]).status_code == 200
    first = Issue.objects.get()
    week = first.week_start + timedelta(days=7)
    second = Issue.objects.create(number=2, week_start=week, grid_day=week, created_by=author)
    AuditEvent.objects.create(actor=author, action='issue_review_approved', target_id=first.pk,
                              details={'fingerprint': 'outdated'})
    client, _, reader = staff('Administrator')
    expected = [review_state(row, reader) for row in (first, second)]
    with CaptureQueriesContext(connection) as queries:
        rows = client.get(URL + '?from=2026-12-10&to=2026-12-23').json()['issues']
    assert [(r['selected'], r['picks'], r['paid_disclosures']) for r in rows] == [(2, 1, 1), (0, 0, 0)]
    assert rows[0]['state'] == 'STALE'
    for row, full in zip(rows, expected, strict=True):
        assert row['state'] == full['state'] and row['ready'] == full['ready']
        assert row['checks_passed'] == sum(check['passed'] for check in full['checks'])
        assert row['checks_total'] == len(full['checks'])
        assert not {'history', 'actions', 'fingerprint'} & row.keys()
    # Each issue has a full readiness roster, a separate grid-day query and one latest decision.
    for model, per_issue in ((IssueEvent, 2), (AuditEvent, 1)):
        reads = [q for q in queries if f'FROM "{model._meta.db_table}"' in q['sql']]
        assert len(reads) == per_issue * len(rows), model.__name__
        assert all('COUNT(' not in q['sql'] for q in reads)


@pytest.mark.parametrize('day,cancelled', [(11, 1), (13, 0)])
def test_no_history_read_without_active_occurrences(occurrences, day, cancelled):
    editor, _, _ = staff('Editor')
    date = f'2026-12-{day}'
    with CaptureQueriesContext(connection) as queries:
        response = editor.get(URL, {'from': date, 'to': date})
    assert response.status_code == 200, response.content
    report = response.json()
    assert report['active'] == 0
    assert report['cancelled'] == cancelled
    actions = ['submit', 'review', 'verify', 'return', 'reject', 'reopen']
    assert report['verification'] == {
        'completed_cycles': 0, 'mean_hours': None,
        'actions': [{'label': action, 'count': 0} for action in actions],
    }
    assert not any(Verification._meta.db_table in q['sql'] for q in queries)


def test_editor_review_history_boundary_and_projection(occurrences):
    editor, _, reviewer = staff('Editor')
    first, second, outside, cancelled, _ = occurrences

    def decision(row, version, action):
        return Verification(occurrence=row, actor_id=row.event.created_by_id if action == 'submit' else reviewer.pk,
                            action=action, version=version, reason='Synthetic private reason')

    # Both active rows share a single cap. Excluded history cannot consume it.
    Verification.objects.bulk_create([
        decision(row, version, ('submit', 'review', 'verify', 'reopen')[version % 4])
        for row in (first, second) for version in range(4, 10004)
    ], batch_size=500)
    Verification.objects.bulk_create([decision(row, 2, 'verify') for row in (outside, cancelled)])
    urls = [URL + PERIOD, URL + 'export/' + PERIOD]
    with CaptureQueriesContext(connection) as queries:
        response, download = [editor.get(url) for url in urls]
    assert response.status_code == download.status_code == 200
    report = response.json()
    assert report['staff'] is None
    assert report['verification']['completed_cycles'] == 5000
    expected = {'submit': 5000, 'verify': 5000, 'reopen': 5000, 'review': 5000, 'reject': 0, 'return': 0}
    assert {r['label']: r['count'] for r in report['verification']['actions']} == expected
    book = load_workbook(BytesIO(download.content))
    assert 'Staff' not in book.sheetnames
    assert dict(list(book['Review actions'].values)[1:]) == expected
    assert dict(book['Summary'].values)['Verified cycles'] == 5000
    book.close()

    history = [q['sql'] for q in queries if Verification._meta.db_table in q['sql']]
    assert len(history) == 2
    for query in history:
        assert 'LIMIT 20001' in query
        assert all(f'"{field}"' not in query for field in ('actor_id', 'reason', 'method', 'evidence'))

    decision(second, 10004, 'submit').save()
    with patch('events.reports.report_workbook') as workbook:
        for url in urls:
            rejected = editor.get(url)
            assert rejected.status_code == 400
            assert '20000 review actions' in str(rejected.json())
        workbook.assert_not_called()


@pytest.mark.parametrize('end,active,cancelled', [('2026-12-10', 1, 0), ('2026-12-11', 1, 1)])
def test_report_day_predicate_and_group_counts(occurrences, end, active, cancelled):
    editor, _, _ = staff('Editor')
    start = '2026-12-10'
    with CaptureQueriesContext(connection) as queries:
        response = editor.get(URL, {'from': start, 'to': end})
    assert response.status_code == 200, response.content
    report = response.json()
    assert (report['active'], report['cancelled']) == (active, cancelled)
    assert report['by_date'] == [{'label': start, 'count': 1}]
    reads = [q['sql'] for q in queries if 'FROM "events_occurrence"' in q['sql']]
    assert any('LIMIT 5001' in sql for sql in reads)
    assert any('GROUP BY' in sql and 'COUNT(*)' in sql for sql in reads)
    assert any('events_verification' in sql for sql in reads)
    predicate = '"editorial_date" =' if start == end else '"editorial_date" BETWEEN'
    assert all(predicate in sql for sql in reads)


@pytest.mark.parametrize('has_issue', [False, True])
def test_report_probes_issues_with_groups_and_keeps_lock_order(occurrences, has_issue):
    editor, token, _ = staff('Editor')
    edition = issue(editor, token) if has_issue else None
    with CaptureQueriesContext(connection) as queries:
        response = editor.get(URL + PERIOD)
    assert response.status_code == 200, response.content
    assert [row['number'] for row in response.json()['issues']] == ([edition['number']] if edition else [])
    sql = [q['sql'] for q in queries]
    reads = [i for i, query in enumerate(sql) if 'FROM "editorial_issue"' in query]
    assert 'GROUP BY' in sql[reads[0]] and 'EXISTS' in sql[reads[0]]
    locks = [i for i, query in enumerate(sql) if '726202603' in query]
    if has_issue:
        assert len(locks) == 1 and reads[0] < locks[0] < reads[1]
        assert 'FOR UPDATE' in sql[reads[1]]
    else:
        assert len(reads) == 1 and not locks


def test_report_omits_issue_probe_without_permission(occurrences):
    from events.reports import report_snapshot

    _, _, user = staff('Editor')
    original = user.has_perm
    day = occurrences[0].editorial_date
    with patch.object(user, 'has_perm', side_effect=lambda perm: perm != 'editorial.view_issue' and original(perm)):
        with CaptureQueriesContext(connection) as queries:
            total, _, _, _, issues = report_snapshot(user, day, day)
    assert total > 0 and issues is None
    assert not any('editorial_issue' in q['sql'] or '726202603' in q['sql'] for q in queries)


def test_literal_catalogue_labels_match_report_workbook(occurrences):
    from catalog.models import Venue

    editor, _, _ = staff('Editor')
    area = occurrences[0].venue.area
    area.name = 'Area_1'
    area.save(update_fields=['name'])
    category = occurrences[0].event.category
    category.label = 'Live_music'
    category.save(update_fields=['label'])
    for row, name in zip(occurrences[:2], ['Room_7', 'Room 7'], strict=True):
        row.venue = Venue.objects.create(name=name, area=area)
        row.save(update_fields=['venue'])
    report = editor.get(URL + PERIOD).json()
    export = editor.get(URL + 'export/' + PERIOD)
    assert export.status_code == 200
    book = load_workbook(BytesIO(export.content), read_only=True)
    try:
        for sheet, expected in [
            ('Venues', [('Room 7 / Area_1', 1), ('Room_7 / Area_1', 1), ('Synthetic venue / Area_1', 1)]),
            ('Categories', [('Live_music', 3)]),
            ('Areas', [('Kampala / Area_1', 3)]),
        ]:
            assert [(r['label'], r['count']) for r in report[sheet.lower()]] == expected
            assert list(book[sheet].values)[1:] == expected
    finally:
        book.close()


@pytest.mark.parametrize('size, use_lookup', [(1000, True), (1001, False)])
def test_editor_category_lookup_boundary_matches_joined_report(occurrences, size, use_lookup):
    from events.models import Event, Occurrence

    editor, _, _ = staff('Editor')
    admin, _, _ = staff('Administrator')
    source = occurrences[0]
    category = source.event.category
    category.label = 'Live, "Jazz" {Kampala} / 🎶'
    category.save(update_fields=['label'])
    uncategorized = Event.objects.create(title='No category', created_by=source.event.created_by)
    Occurrence.objects.bulk_create([
        Occurrence(event=uncategorized if i == 0 else source.event,
                   editorial_date=source.editorial_date, venue=source.venue)
        for i in range(size - 1)
    ])
    day = {'from': '2026-12-10', 'to': '2026-12-10'}
    with CaptureQueriesContext(connection) as queries:
        report = editor.get(URL, day).json()
    grouped = [q["sql"] for q in queries if "GROUP BY" in q["sql"] and "events_occurrence" in q["sql"]]
    reference = admin.get(URL, day).json()
    assert report['staff'] is None and reference['staff'] is not None
    assert report == {**reference, 'staff': None}
    assert report['active'] == size
    assert report['categories'] == [
        {'id': str(source.event.category_id), 'label': source.event.category.label, 'count': size - 1},
        {'id': None, 'label': 'Not specified', 'count': 1},
    ]
    assert len(grouped) == 1
    assert ('FROM "events_event"' in grouped[0]) is use_lookup
    assert ('JOIN "events_event"' in grouped[0]) is not use_lookup
    if use_lookup:
        assert grouped[0].count('FROM "events_event"') == 1


@pytest.mark.parametrize('role', ['Editor', 'Administrator'])
def test_compact_review_snapshot_preserves_role_and_version_order(occurrences, role):
    from events.reports import report_snapshot

    _, _, user = staff(role)
    row = occurrences[0]
    verified = Verification.objects.create(occurrence=row, actor=user, action='verify',
                                           reason='Private verification detail', version=3)
    submitted = Verification.objects.create(occurrence=row, actor=row.event.created_by,
                                            action='submit', reason='Private source', version=2)
    _, _, history, _, _ = report_snapshot(user, row.editorial_date, row.editorial_date)
    assert all(isinstance(item, tuple) for item in history)
    fields = ('occurrence_id', 'action', 'created_at')
    if role == 'Administrator':
        fields += ('actor_id',)
    assert [item for item in history if item.occurrence_id == row.pk] == [
        tuple(getattr(decision, name) for name in fields) for decision in (submitted, verified)
    ]
