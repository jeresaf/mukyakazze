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
