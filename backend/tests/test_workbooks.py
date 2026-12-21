from datetime import date,time
from io import BytesIO
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from openpyxl import Workbook,load_workbook
from accounts.models import AuditEvent
from events.models import Occurrence
from events.workbooks import HEADERS
from test_events import staff, catalog, full, draft

pytestmark=pytest.mark.django_db
URL='/api/v1/admin/events/workbook/'

def workbook(*, duplicate=False, mock=False, formula=False, venue='Test venue', title='Imported synthetic event', amount=None):
    w=Workbook();s=w.active;s.title='Events';s.append(HEADERS)
    row=[None,title,'MUSIC',date(2026,12,11),time(0,30),time(2),venue,'Test area',amount,None,None,'Test promoter','0700000000','legacy@example.test','Verified','AB',1,'Legacy pick','No','No',None,1,'Private note',None,None,None]
    if formula:row[1]='=1+1'
    s.append(row)
    if duplicate:s.append(row)
    if mock:w.create_sheet('Issue').append(['Mock Label','MOCK-UP'])
    b=BytesIO();w.save(b);return b.getvalue()

def submit(c,t,b,mode='preview',**extra):
    return c.post(URL+'import/',{'file':SimpleUploadedFile('collector.xlsx',b),'mode':mode,**extra},HTTP_X_CSRFTOKEN=t)

def test_preview_commit_replay(catalog):
    c,t,u=staff('Editor','importer');b=workbook()
    p=submit(c,t,b);assert p.status_code==200,p.content
    data=p.json();assert data['can_commit'] and data['ready']==1 and Occurrence.objects.count()==0
    assert data['rows'][0]['actual_start']=='2026-12-12T00:30:00+03:00'
    assert submit(c,t,b,'commit',token=data['token']).status_code==400
    result=submit(c,t,b,'commit',token=data['token'],confirm='yes');assert result.status_code==201,result.content
    row=Occurrence.objects.get();assert row.status=='DRAFT' and row.submitted_by is None and row.prices.get().kind=='UNKNOWN'
    entry=AuditEvent.objects.get(action='event_workbook_imported',target_id=row.pk);assert entry.details['legacy']['Verified By']=='AB'
    assert submit(c,t,b,'commit',token=data['token'],confirm='yes').status_code==400
    assert Occurrence.objects.count()==1

@pytest.mark.parametrize('options',[{'duplicate':True},{'mock':True},{'formula':True},{'venue':'Missing venue'}])
def test_invalid_preview_no_writes(catalog,options):
    c,t,_=staff('Administrator','admin');p=submit(c,t,workbook(**options));assert p.status_code==200,p.content
    assert not p.json()['can_commit'] and not p.json()['token'] and Occurrence.objects.count()==0

def test_permissions_and_changed_file(catalog):
    c,t,_=staff('Editor','editor');other,ot,_=staff('Editor','other');collector,ct,_=staff('Collector','collector')
    b=workbook();token=submit(c,t,b).json()['token']
    assert submit(collector,ct,b).status_code==403
    assert collector.get(URL+'export/').status_code==403
    assert submit(other,ot,b,'commit',token=token,confirm='yes').status_code==400
    assert submit(c,t,workbook(title='Changed'),'commit',token=token,confirm='yes').status_code==400
    assert c.post(URL+'import/',{'file':SimpleUploadedFile('collector.xlsx',b)}).status_code==403
    assert Occurrence.objects.count()==0

def test_export_safe_strings_and_private_exclusion(full):
    c,t,_=staff('Administrator','admin');draft(c,t,{**full,'title':'=1+1','notes':'Private secret note'})
    r=c.get(URL+'export/');assert r.status_code==200,r.content
    w=load_workbook(BytesIO(r.content));s=w['Event report']
    assert s['C2'].value=='=1+1' and s['C2'].data_type=='s'
    assert 'Private secret note' not in str(list(s.values))
    assert w['Ticket prices']['C2'].value=='UNKNOWN'
    assert AuditEvent.objects.filter(action='event_workbook_exported').exists()


def test_safe_row_writes_literals_without_dimension_scan(monkeypatch):
    from openpyxl.worksheet.worksheet import Worksheet
    from events.workbooks import safe_row

    book = Workbook()
    sheet = book.active
    def unexpected_scan(self):
        raise AssertionError('safe_row must not scan existing worksheet dimensions')
    with monkeypatch.context() as patch:
        patch.setattr(Worksheet, 'max_row', property(unexpected_scan))
        for _ in range(50):
            safe_row(sheet, ['=1+1', '#N/A', '+123', '-123', '@name', 15, True, None])
    buf = BytesIO()
    book.save(buf)
    restored = load_workbook(BytesIO(buf.getvalue()))
    assert restored.active.max_row == 50
    for row in restored.active.iter_rows(max_col=8):
        assert [cell.value for cell in row[:7]] == ['=1+1', '#N/A', '+123', '-123', '@name', 15, True]
        assert [cell.data_type for cell in row[:7]] == ['s', 's', 's', 's', 's', 'n', 'b']
        assert row[7].value is None
    restored.close()
    book.close()


def test_reversed_export_dates_rejected_without_success_audit():
    client, _, _ = staff('Editor', 'invalid-period')
    response = client.get(URL + 'export/', {'from': '2026-12-12', 'to': '2026-12-11'})
    assert response.status_code == 400
    assert 'end date' in str(response.json()['fields']['to']).lower()
    assert not AuditEvent.objects.filter(action='event_workbook_exported').exists()


def test_overnight_import_reconciles_ticket_prices_and_private_fees(catalog):
    client, token, _ = staff('Editor', 'ticket-reconciliation')
    source = load_workbook(BytesIO(workbook()))
    sheet = source['Events']
    template = list(next(sheet.iter_rows(min_row=2, values_only=True)))
    sheet.delete_rows(2)
    expected = [
        ('Paid', 25000, None, 'PAID', 25000),
        ('Free', 0, None, 'FREE', 0),
        ('Conditional', 0, 'Before midnight', 'CONDITIONAL_FREE', None),
        ('Unconfirmed', None, None, 'UNKNOWN', None),
    ]
    for title, amount, note, _, _ in expected:
        row = template.copy()
        row[1], row[8], row[9] = title, amount, note
        row[19], row[20] = 'Yes', 987654
        sheet.append(row)
    buf = BytesIO()
    source.save(buf)
    source.close()
    data = buf.getvalue()
    preview = submit(client, token, data).json()
    assert preview['can_commit'] and preview['ready'] == len(expected)
    assert [(r['title'], r['price_type'], r['amount_ugx']) for r in preview['rows']] == [
        (title, kind, ugx) for title, _, _, kind, ugx in expected]
    result = submit(client, token, data, 'commit', token=preview['token'], confirm='yes')
    assert result.status_code == 201, result.content
    ids = result.json()['ids']
    assert len(set(ids)) == len(expected)
    for pk in ids:
        entry = AuditEvent.objects.get(action='event_workbook_imported', target_id=pk)
        assert entry.details['legacy']['Feature Fee (UGX)'] == '987654'
    day = '2026-12-11'
    for bounds, count in [
        ({'from': day, 'to': day}, 4),
        ({'from': '2026-12-12', 'to': '2026-12-12'}, 0),
        ({'from': day}, 4), ({'to': day}, 4),
        ({'from': '2026-12-12'}, 0), ({'to': '2026-12-10'}, 0),
    ]:
        response = client.get(URL + 'export/', bounds)
        assert response.status_code == 200
        book = load_workbook(BytesIO(response.content), data_only=False)
        try:
            events = list(book['Event report'].values)[1:]
            prices = list(book['Ticket prices'].values)[1:]
            assert len(events) == len(prices) == count
            assert '987654' not in str((events, prices))
            if count:
                assert {r[0]: r[2] for r in events} == dict(zip(ids, [e[0] for e in expected], strict=True))
                assert all(r[7:10] == (day, '2026-12-12T00:30:00+03:00',
                                       '2026-12-12T02:00:00+03:00') for r in events)
                assert {r[0]: r[1:5] for r in prices} == {
                    pk: ('General', kind, ugx, note)
                    for pk, (_, _, note, kind, ugx) in zip(ids, expected, strict=True)}
        finally:
            book.close()


def test_export_xml_safe_literal_text_on_both_sheets(full):
    client, token, _ = staff('Administrator', 'admin')
    description = 'Music\tlive\nKampala\x01 🎶'
    draft(client, token, {**full, 'description': description})
    occurrence = Occurrence.objects.get()
    occurrence.prices.update(note='\ufffe=1+1\uffff')
    response = client.get(URL + 'export/')
    assert response.status_code == 200
    book = load_workbook(BytesIO(response.content), data_only=False)
    try:
        assert book['Event report']['M2'].value == 'Music\tlive\nKampala 🎶'
        note = book['Ticket prices']['E2']
        assert (note.data_type, note.value) == ('s', '=1+1')
    finally:
        book.close()
    assert occurrence.event.description == description
    assert occurrence.prices.get().note == '\ufffe=1+1\uffff'


def test_export_reads_only_report_fields_and_batches_prices(full):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    client, token, _ = staff('Editor', 'editor')
    draft(client, token, {**full, 'notes': 'Internal only'})
    first = Occurrence.objects.get()
    first.prices.create(tier='Gallery', kind='PAID', amount_ugx=50000)
    Occurrence.objects.create(event=first.event, editorial_date=first.editorial_date)
    with CaptureQueriesContext(connection) as queries:
        response = client.get(URL + 'export/')
    assert response.status_code == 200
    book = load_workbook(BytesIO(response.content), read_only=True)
    try:
        events = {row[0]: row for row in list(book['Event report'].values)[1:]}
        assert len(events) == 2
        assert events[str(first.pk)][4:7] == ('Test venue', 'Test area', 'Test promoter')
        prices = list(book['Ticket prices'].values)[1:]
        assert {(r[0], r[1], r[3]) for r in prices} == {
            (str(first.pk), 'General', None), (str(first.pk), 'Gallery', 50000)}
    finally:
        book.close()
    reads = [q['sql'] for q in queries if 'FROM "events_' in q['sql'] or 'FROM "catalog_' in q['sql']]
    assert len(reads) == 2
    for column in ('notes', 'source', 'contact_phone', 'contact_email', 'poster_id'):
        assert f'"{column}"' not in reads[0]


def test_over_limit_export_does_not_fetch_prices_or_log_success(full):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    client, token, _ = staff('Administrator', 'admin')
    draft(client, token, full)
    event = Occurrence.objects.get().event
    Occurrence.objects.bulk_create([Occurrence(event=event) for _ in range(5000)], batch_size=500)
    with CaptureQueriesContext(connection) as queries:
        response = client.get(URL + 'export/')
    assert response.status_code == 400 and b'5000 occurrences' in response.content
    assert not any('FROM "events_price"' in q['sql'] for q in queries)
    assert not AuditEvent.objects.filter(action='event_workbook_exported').exists()
