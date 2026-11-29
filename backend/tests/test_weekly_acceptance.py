"""One persisted seven-event edition through the actual admin APIs and role boundaries."""
from datetime import date, timedelta
import pytest
from accounts.models import AuditEvent
from catalog.models import Area, Category, City, Venue
from events.models import Occurrence, Verification
from editorial.models import Issue, IssueEvent, ComingUp
from test_editorial import BASE, URL, staff, write, issue, roster, cover_payload, create_image, feature_payload, teaser_payload, review_action

pytestmark = pytest.mark.django_db


def ok(response, status=200):
    assert response.status_code == status, response.content
    return response.json()


def test_weekly_edition_from_collection_to_independent_approval():
    collector, ct, creator = staff('Collector')
    verifier, vt, reviewer = staff('Verifier')
    editor, et, curator = staff('Editor')
    admin, at, approver = staff('Administrator')
    category = Category.objects.get(code='MUSIC')
    city = City.objects.get(name='Kampala', country__name='Uganda')
    venue = Venue.objects.create(name='Weekly acceptance venue', area=Area.objects.create(name='Weekly acceptance area', city=city))
    entries = []
    for n in range(7):
        day = (date(2026, 12, 10) + timedelta(days=n)).isoformat()
        draft = ok(write(collector, ct, 'post', BASE+'events/', {
            'title': f'Weekly acceptance event {n}', 'category_id': str(category.pk),
            'venue_id': str(venue.pk), 'editorial_date': day,
            'starts_at': day+'T19:00:00+03:00', 'source': 'Synthetic confirmed source',
            'price_type': 'FREE', 'amount_ugx': 0}), 201)
        actions = BASE+'events/'+draft['id']+'/actions/'
        submitted = ok(write(collector, ct, 'post', actions, {'action':'submit','expected_version':draft['version']}))
        reviewed = ok(write(verifier, vt, 'post', actions, {'action':'review','expected_version':submitted['version'],'reason':'Independent source review'}))
        verified = ok(write(verifier, vt, 'post', actions, {'action':'verify','expected_version':reviewed['version'],
                         'reason':'Independent confirmation','method':'Synthetic call','evidence':'Synthetic confirmation'}))
        assert verified['status'] == 'VERIFIED'
        entries.append({'occurrence_id':draft['id'],'occurrence_version':verified['version'], 'rank':n+1,'why_go':'Synthetic recommendation'})
    edition = issue(editor, et)
    path = URL+edition['id']+'/'
    candidates = ok(editor.get(path+'candidates/'))
    assert {r['occurrence_id'] for r in candidates['results']} == {r['occurrence_id'] for r in entries}
    edition = ok(roster(editor, et, edition, entries))
    edition = ok(write(editor, et, 'patch', path, {'expected_version':edition['version'],'picks_byline':'Synthetic curator','picks_intro':'Seven verified events'}))
    cover = create_image(editor, et, 'cover'); photo = create_image(editor, et, 'photo')
    edition = ok(write(editor, et, 'put', path+'cover/', cover_payload(expected_version=edition['version'], photo_id=cover, headshot_id=photo,
                           lines=[{'title':f'Headline {n}','body':'Synthetic text'} for n in range(3)])))
    edition = ok(write(editor, et, 'put', path+'grid/', {'expected_version':edition['version'], 'entries':[{
        'occurrence_id':entries[1]['occurrence_id'], 'occurrence_version':entries[1]['occurrence_version'],'span':1}]}))
    assert edition['placements'] and not edition['warnings']
    edition = ok(write(editor, et, 'put', path+'feature/', feature_payload(expected_version=edition['version'])))
    ok(write(editor, et, 'put', path+'teasers/', {'expected_version':edition['version'],'entries':[teaser_payload()]}))
    state = ok(editor.get(path+'review/')); assert state['ready'], state
    submitted = ok(review_action(editor, et, path, state, 'submit'))
    assert submitted['state'] == 'SUBMITTED'
    assert review_action(editor, et, path, submitted, 'approve', review_teasers=True).status_code == 403
    seen = ok(admin.get(path+'review/'))
    assert review_action(admin, at, path, seen, 'approve').status_code == 400
    approved = ok(review_action(admin, at, path, seen, 'approve', review_teasers=True))
    assert approved['state'] == 'APPROVED'
    assert review_action(admin, at, path, seen, 'approve', review_teasers=True).status_code == 409
    assert ok(editor.get(path+'review/'))['fingerprint'] == approved['fingerprint']
    assert Issue.objects.count() == 1 and IssueEvent.objects.count() == 7 and ComingUp.objects.count() == 1
    assert Occurrence.objects.filter(status='VERIFIED').count() == 7
    assert Verification.objects.filter(actor=reviewer,action='verify').count() == 7
    assert AuditEvent.objects.filter(actor=creator,action='event_created').count() == 7
    assert AuditEvent.objects.filter(actor=curator,action='issue_review_submitted').count() == 1
    assert AuditEvent.objects.filter(actor=approver,action='issue_review_approved').count() == 1
    report = ok(admin.get(BASE+'reports/?from=2026-12-10&to=2026-12-16'))
    assert report['active'] == 7 and report['verification']['completed_cycles'] == 7
    assert report['issues'][0]['state'] == 'APPROVED' and report['issues'][0]['selected'] == 7
