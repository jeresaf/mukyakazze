import pytest
from django.contrib.auth.models import Group
from django.db import DatabaseError, transaction
from django.test import Client
from accounts.models import User, AuditEvent
from accounts.services import provision_roles
from catalog.models import Category, Country, City, Area, Venue, Promoter
from events.models import Occurrence, Price, Verification

pytestmark = pytest.mark.django_db
BASE='/api/v1/admin/'
URL=BASE+'events/'
PASSWORD='Event-test-only-49!'

@pytest.fixture
def catalog():
    category=Category.objects.get(code='MUSIC')
    city=City.objects.get(name='Kampala',country__name='Uganda')
    area=Area.objects.create(city=city,name='Test area')
    venue=Venue.objects.create(area=area,name='Test venue')
    promoter=Promoter.objects.create(name='Test promoter')
    return category,venue,promoter

@pytest.fixture
def full(catalog):
    category,venue,promoter=catalog
    return {'title':'Synthetic test event','category_id':str(category.pk),'venue_id':str(venue.pk),'promoter_id':str(promoter.pk),'editorial_date':'2026-12-11','starts_at':'2026-12-12T00:30:00+03:00','ends_at':'2026-12-12T02:00:00+03:00','source':'Synthetic promoter confirmation','price_type':'UNKNOWN','amount_ugx':None}

def staff(role, name):
    provision_roles()
    user=User.objects.create_user(name+'@example.test',PASSWORD)
    user.groups.add(Group.objects.get(name=role))
    c=Client(enforce_csrf_checks=True)
    token=c.get(BASE+'auth/session/').json()['csrf_token']
    r=c.post(BASE+'auth/login/',{'email':user.email,'password':PASSWORD},content_type='application/json',HTTP_X_CSRFTOKEN=token)
    assert r.status_code==200,r.content
    return c,r.json()['csrf_token'],user

def write(c,t,method,url,body):
    return getattr(c,method)(url,body,content_type='application/json',HTTP_X_CSRFTOKEN=t)

def draft(c,t,body):
    r=write(c,t,'post',URL,body)
    assert r.status_code==201,r.content
    return r.json()

def action(c,t,row,name,**extra):
    return write(c,t,'post',URL+row['id']+'/actions/',{'action':name,'expected_version':row['version'],**extra})

def successful(r):
    assert r.status_code==200,r.content
    return r.json()

def test_incomplete_draft_and_edit(full):
    c,t,_=staff('Collector','collector')
    row=draft(c,t,{'title':'Incomplete'})
    assert row['status']=='DRAFT' and row['price_type']=='UNKNOWN' and row['amount_ugx'] is None
    assert action(c,t,row,'submit').status_code==400
    changed=successful(write(c,t,'patch',URL+row['id']+'/',{**full,'expected_version':1}))
    assert changed['starts_at']=='2026-12-12T00:30:00+03:00'
    assert changed['editorial_date']=='2026-12-11'
    assert write(c,t,'patch',URL+row['id']+'/',{'title':'stale','expected_version':1}).status_code==409
    assert successful(action(c,t,changed,'submit'))['status']=='SUBMITTED'

def test_workflow_and_history(full):
    c,t,owner=staff('Collector','owner'); v,vt,verifier=staff('Verifier','reviewer')
    row=draft(c,t,full); row=successful(action(c,t,row,'submit'))
    assert write(c,t,'patch',URL+row['id']+'/',{'title':'changed','expected_version':row['version']}).status_code==409
    assert action(c,t,row,'review',reason='Review').status_code==403
    row=successful(action(v,vt,row,'review',reason='Review started'))
    assert action(v,vt,row,'verify',reason='Confirmed').status_code==400
    row=successful(action(v,vt,row,'verify',reason='Confirmed',method='Promoter call',evidence='Synthetic reference'))
    assert row['status']=='VERIFIED' and row['amount_ugx'] is None
    history=v.get(URL+row['id']+'/history/').json()
    assert history['count']==3
    assert history['results'][0]['actor_id']==str(verifier.pk)
    assert AuditEvent.objects.filter(actor=verifier,action='event_verify',target_id=row['id']).exists()
    row=successful(action(v,vt,row,'cancel',reason='Cancelled by organiser'))
    assert row['is_cancelled'] and row['status']=='VERIFIED'
    row=successful(action(v,vt,row,'restore',reason='Rescheduled'))
    assert not row['is_cancelled'] and row['status']=='DRAFT'

def test_owner_scope_and_publisher(full):
    c,t,_=staff('Collector','one'); other,ot,_=staff('Collector','two'); v,vt,_=staff('Verifier','v'); p,pt,_=staff('Publisher','pub')
    row=draft(c,t,full); detail=URL+row['id']+'/'
    assert other.get(detail).status_code==404
    assert other.get(detail+'history/').status_code==404
    assert write(other,ot,'patch',detail,{'title':'unauthorized','expected_version':1}).status_code==404
    assert other.get(URL).json()['count']==0
    assert v.get(detail).status_code==404
    assert p.get(URL).status_code==403
    row=successful(action(c,t,row,'submit'))
    assert v.get(detail).status_code==200
    assert write(v,vt,'patch',detail,{'title':'unauthorized','expected_version':row['version']}).status_code==403

def test_no_self_review(full):
    c,t,_=staff('Editor','editor')
    row=successful(action(c,t,draft(c,t,full),'submit'))
    assert action(c,t,row,'review',reason='Own event').status_code==403

def test_return_correct_resubmit(full):
    c,t,_=staff('Collector','owner'); v,vt,_=staff('Verifier','v')
    row=successful(action(c,t,draft(c,t,full),'submit'))
    row=successful(action(v,vt,row,'return',reason='Correct price'))
    assert row['status']=='RETURNED'
    row=successful(write(c,t,'patch',URL+row['id']+'/',{'expected_version':row['version'],'price_type':'PAID','amount_ugx':25000}))
    assert row['status']=='DRAFT' and row['amount_ugx']==25000
    row=successful(action(c,t,row,'submit'))
    assert row['status']=='SUBMITTED'

@pytest.mark.parametrize('overrides',[
    {'price_type':'FREE','amount_ugx':None}, {'price_type':'UNKNOWN','amount_ugx':0}, {'price_type':'PAID','amount_ugx':0},
    {'ends_at':'2026-12-11T23:00:00+03:00'}, {'editorial_date':'2026-12-10'}, {'status':'VERIFIED'}, {'ticket_url':'ftp://example.test/ticket'}
])
def test_invalid_inputs(full,overrides):
    c,t,_=staff('Collector','owner')
    assert write(c,t,'post',URL,{**full,**overrides}).status_code==400
    assert Occurrence.objects.count()==0

def test_duplicate_archived_ref_and_free(full,catalog):
    c,t,_=staff('Collector','owner')
    row=draft(c,t,{**full,'price_type':'FREE','amount_ugx':0})
    assert row['amount_ugx']==0
    assert write(c,t,'post',URL,{**full,'title':full['title'].upper()}).status_code==400
    assert c.get(URL+'?search=Synthetic&from=2026-12-11&to=2026-12-11').json()['count']==1
    category,_,_=catalog;category.is_active=False;category.save()
    assert action(c,t,row,'submit').status_code==400

def test_reopen_and_decision_append_only(full):
    c,t,_=staff('Administrator','admin'); v,vt,_=staff('Verifier','v')
    row=successful(action(c,t,draft(c,t,full),'submit'))
    row=successful(action(v,vt,row,'review',reason='Review'))
    row=successful(action(v,vt,row,'reject',reason='Synthetic rejection'))
    assert row['status']=='REJECTED'
    row=successful(action(c,t,row,'reopen',reason='New information'))
    assert row['status']=='DRAFT'
    record=Verification.objects.filter(occurrence_id=row['id']).first()
    with pytest.raises(DatabaseError), transaction.atomic():
        Verification.objects.filter(pk=record.pk).update(reason='Changed')
    with pytest.raises(DatabaseError), transaction.atomic():
        Verification.objects.filter(pk=record.pk).delete()

def test_csrf_and_anonymous(full):
    c,t,_=staff('Collector','owner')
    assert Client().get(URL).status_code==403
    assert c.post(URL,full,content_type='application/json').status_code==403

# Phase 03B.1: shared event identity, independent schedules and ticket tiers.
def repeat(c,t,row,dates):
    return write(c,t,'post',URL+row['id']+'/repeat/',{'expected_version':row['version'],'dates':dates})

def tiers(c,t,row,items):
    return write(c,t,'put',URL+row['id']+'/ticket-tiers/',{'expected_version':row['version'],'tiers':items})

VIP={'tier':'VIP','kind':'PAID','amount_ugx':50000,'note':'','ticket_url':''}

def test_repeat_overnight_shared_identity(full):
    c,t,u=staff('Collector','owner')
    row=draft(c,t,full)
    r=repeat(c,t,row,['2026-12-18','2026-12-25'])
    assert r.status_code==201,r.content
    data=r.json(); assert data['source']['version']==2 and data['source']['shared_event']
    assert len(data['created_ids'])==2
    child=c.get(URL+data['created_ids'][0]+'/').json()
    assert child['event_id']==row['event_id'] and child['status']=='DRAFT'
    assert child['starts_at']=='2026-12-19T00:30:00+03:00'
    assert child['ends_at']=='2026-12-19T02:00:00+03:00'
    assert child['editorial_date']=='2026-12-18'
    assert AuditEvent.objects.filter(actor=u,action='event_occurrence_created').count()==2
    assert repeat(c,t,row,['2027-01-01']).status_code==409
    changed=successful(write(c,t,'patch',URL+child['id']+'/',{'expected_version':1,'notes':'Changed session only','title':row['title']}))
    assert changed['notes']=='Changed session only'
    assert write(c,t,'patch',URL+child['id']+'/',{'expected_version':2,'title':'Changed shared title'}).status_code==400
    assert successful(action(c,t,changed,'submit'))['status']=='SUBMITTED'
    assert c.get(URL+row['id']+'/').json()['status']=='DRAFT'

def test_repeat_atomic_and_invalid_dates(full):
    c,t,_=staff('Collector','owner'); row=draft(c,t,full)
    draft(c,t,{**full,'editorial_date':'2026-12-25','starts_at':'2026-12-26T00:30:00+03:00','ends_at':'2026-12-26T02:00:00+03:00'})
    for dates in [['2026-12-18','2026-12-25'],['2026-12-11'],['2026-12-18','2026-12-18'],['2028-01-01'],[]]:
        assert repeat(c,t,row,dates).status_code==400
        assert Occurrence.objects.count()==2
        assert c.get(URL+row['id']+'/').json()['version']==1
    incomplete=draft(c,t,{'title':'Incomplete'})
    assert repeat(c,t,incomplete,['2026-12-18']).status_code==400

def test_repeat_scope_and_state(full):
    c,t,_=staff('Collector','owner'); a,at,_=staff('Administrator','admin'); other,ot,_=staff('Collector','other')
    row=draft(c,t,full)
    assert repeat(other,ot,row,['2026-12-18']).status_code==404
    assert repeat(a,at,row,['2026-12-18']).status_code==403
    row=successful(action(c,t,row,'submit'))
    assert repeat(c,t,row,['2026-12-18']).status_code==409

def test_ticket_tiers_replace_copy_and_audit(full):
    c,t,u=staff('Collector','owner'); row=draft(c,t,full)
    row=successful(tiers(c,t,row,[VIP,{'tier':'Early bird','kind':'FREE','amount_ugx':0}]))
    assert row['version']==2
    assert Price.objects.filter(occurrence_id=row['id']).count()==3
    assert AuditEvent.objects.filter(actor=u,action='event_ticket_tiers_updated',target_id=row['id']).exists()
    r=repeat(c,t,row,['2026-12-18']); assert r.status_code==201,r.content
    child=r.json()['created_ids'][0]; source=r.json()['source']
    assert Price.objects.filter(occurrence_id=child).count()==3
    assert Price.objects.get(occurrence_id=child,tier='VIP').amount_ugx==50000
    source=successful(tiers(c,t,source,[]))
    assert Price.objects.filter(occurrence_id=row['id']).count()==1
    assert Price.objects.filter(occurrence_id=child).count()==3
    assert c.get(URL+child+'/ticket-tiers/').json()['version']==1

def test_ticket_tier_validation_and_stale(full):
    c,t,_=staff('Collector','owner'); row=draft(c,t,full)
    for items in [[VIP,{**VIP,'tier':'vip'}],[{**VIP,'tier':'General'}],[{**VIP,'amount_ugx':0}],[{**VIP,'kind':'CONDITIONAL_FREE','amount_ugx':None}],[{**VIP,'ticket_url':'ftp://example.test/t'}]]:
        assert tiers(c,t,row,items).status_code==400
        assert Price.objects.filter(occurrence_id=row['id']).count()==1
    updated=successful(tiers(c,t,row,[VIP])); assert updated['version']==2
    assert tiers(c,t,row,[]).status_code==409
    assert Price.objects.filter(occurrence_id=row['id']).count()==2

def test_tier_scope_and_locked_state(full):
    c,t,_=staff('Collector','owner'); other,ot,_=staff('Collector','other'); v,vt,_=staff('Verifier','reviewer')
    row=draft(c,t,full)
    assert other.get(URL+row['id']+'/ticket-tiers/').status_code==404
    assert tiers(other,ot,row,[VIP]).status_code==404
    row=successful(action(c,t,row,'submit'))
    assert v.get(URL+row['id']+'/ticket-tiers/').status_code==200
    assert tiers(v,vt,row,[VIP]).status_code==403
    assert tiers(c,t,row,[VIP]).status_code==409

def test_scoped_statistics_and_filters(full,catalog):
    c,t,_=staff('Collector','owner'); other,ot,_=staff('Collector','other'); a,at,_=staff('Administrator','admin'); p,pt,_=staff('Publisher','pub')
    row=draft(c,t,full); draft(other,ot,{'title':'Another private draft'})
    category,venue,promoter=catalog
    for key,value in [('category',category.pk),('venue',venue.pk),('area',venue.area_id),('promoter',promoter.pk),('event',row['event_id'])]:
        assert c.get(URL+'?'+key+'='+str(value)).json()['count']==1
    assert c.get(URL+'?cancelled=invalid').status_code==400
    assert c.get(URL+'?venue=invalid').status_code==400
    assert c.get(URL+'statistics/').json()['active']==1
    assert a.get(URL+'statistics/').json()['active']==2
    assert p.get(URL+'statistics/').status_code==403
    row=successful(action(a,at,row,'cancel',reason='Synthetic cancellation'))
    assert c.get(URL+'statistics/').json()['cancelled']==1
    assert c.get(URL+'statistics/').json()['active']==0
    assert c.get(URL+'?cancelled=true').json()['count']==1
    assert c.get(URL+'?cancelled=false').json()['count']==0


def assign(c,t,row,collector=None,reviewer=None):
    return write(c,t,'put',URL+row['id']+'/assignments/',{'expected_version':row['version'],'collector_id':str(collector.pk) if collector else None,'reviewer_id':str(reviewer.pk) if reviewer else None})


def test_assignment_scope_and_reassignment(full):
    owner,ot,_=staff('Collector','owner'); c,t,u=staff('Collector','assigned'); other,_,_=staff('Collector','other'); a,at,admin=staff('Administrator','admin')
    row=draft(owner,ot,full); detail=URL+row['id']+'/'
    assert c.get(detail).status_code==404
    assert c.get(URL+'assignment-choices/?role=collector').status_code==403
    assert assign(owner,ot,row,u).status_code==403
    row=successful(assign(a,at,row,u))
    assert c.get(detail).status_code==200 and other.get(detail).status_code==404
    assert c.get(URL+'?assigned=collection').json()['count']==1
    assert c.get(detail+'assignments/').json()['collector_id']==str(u.pk)
    assert 'collector_name' not in c.get(detail+'assignments/').json()
    assert assign(a,at,{**row,'version':1},u).status_code==409
    row=successful(write(c,t,'patch',detail,{'expected_version':row['version'],'notes':'Assigned staff edit'}))
    row=successful(assign(a,at,row))
    assert c.get(detail).status_code==404 and owner.get(detail).status_code==200
    assert AuditEvent.objects.filter(actor=admin,target_id=row['id'],action='event_assignments_updated').count()==2


def test_assigned_review_and_independent_editor(full):
    c,t,_=staff('Collector','owner'); a,at,admin=staff('Administrator','admin'); v,vt,verifier=staff('Verifier','reviewer'); other,ot,_=staff('Verifier','other')
    row=draft(c,t,full)
    row=successful(write(a,at,'patch',URL+row['id']+'/',{'expected_version':row['version'],'notes':'Editor contribution'}))
    assert assign(a,at,row,reviewer=admin).status_code==400
    row=successful(assign(a,at,row,reviewer=verifier))
    row=successful(action(c,t,row,'submit'))
    assert v.get(URL+'?assigned=review').json()['count']==1
    assert action(other,ot,row,'review',reason='Not assigned').status_code==403
    assert action(a,at,row,'review',reason='Contributor').status_code==403
    row=successful(action(v,vt,row,'review',reason='Assigned review'))
    row=successful(action(v,vt,row,'verify',reason='Independent',method='Call',evidence='Synthetic'))
    assert assign(a,at,row).status_code==409


def test_assignment_role_validation(full):
    a,t,admin=staff('Administrator','admin'); c,ct,collector=staff('Collector','collector'); p,pt,publisher=staff('Publisher','pub'); v,vt,verifier=staff('Verifier','reviewer')
    row=draft(a,t,full)
    assert assign(a,t,row,collector=publisher).status_code==400
    assert assign(a,t,row,reviewer=collector).status_code==400
    assert assign(a,t,row,collector=verifier,reviewer=verifier).status_code==400
    assert assign(a,t,row,reviewer=admin).status_code==400
    verifier.is_active=False;verifier.save(update_fields=['is_active'])
    assert assign(a,t,row,reviewer=verifier).status_code==400
    choices=a.get(URL+'assignment-choices/?role=reviewer').json()['results']
    assert str(verifier.pk) not in [x['id'] for x in choices]


def make_event_image(c,t,kind='photo'):
    from io import BytesIO
    from PIL import Image
    from django.core.files.uploadedfile import SimpleUploadedFile
    b=BytesIO();Image.new('RGB',(16,12),'blue').save(b,format='PNG')
    response=c.post(BASE+'media/',{'name':'Synthetic '+kind,'kind':kind,'file':SimpleUploadedFile('image.png',b.getvalue(),content_type='image/png')},HTTP_X_CSRFTOKEN=t)
    assert response.status_code==201,response.content
    return response.json()['id']


def attachments(c,t,row,ids):
    return write(c,t,'put',URL+row['id']+'/attachments/',{'expected_version':row['version'],'asset_ids':ids})


def test_attachment_order_scope_and_repeated_copy(full):
    a,at,_=staff('Administrator','admin'); c,t,_=staff('Collector','owner'); other,ot,_=staff('Collector','other')
    photo=make_event_image(a,at);poster=make_event_image(a,at,'poster')
    row=draft(c,t,full);detail=URL+row['id']+'/'
    assert other.get(detail+'attachments/').status_code==404
    row=successful(attachments(c,t,row,[photo,poster]))
    assert [i['asset_id'] for i in c.get(detail+'attachments/').json()['images']]==[photo,poster]
    assert attachments(c,t,{**row,'version':1},[]).status_code==409
    row=successful(attachments(c,t,row,[poster,photo]))
    r=write(c,t,'post',detail+'repeat/',{'expected_version':row['version'],'dates':['2026-12-18']})
    assert r.status_code==201,r.content
    child=r.json()['created_ids'][0]
    assert [i['asset_id'] for i in c.get(URL+child+'/attachments/').json()['images']]==[poster,photo]
    assert c.get(URL+child+'/assignments/').json()['collector_id'] is None
    assert AuditEvent.objects.filter(target_id=row['id'],action='event_attachments_updated').count()==2


def test_attachment_validation_and_archived_asset(full):
    a,at,_=staff('Administrator','admin'); c,t,_=staff('Collector','owner')
    photo=make_event_image(a,at);poster=make_event_image(a,at,'poster');logo=make_event_image(a,at,'logo')
    row=draft(c,t,{**full,'poster_id':poster})
    for ids in ([photo,photo],[poster],[logo],[photo]*13):
        assert attachments(c,t,row,ids).status_code==400
    row=successful(attachments(c,t,row,[photo]))
    assert write(a,at,'patch',BASE+'media/'+photo+'/',{'expected_version':1,'is_active':False}).status_code==200
    assert action(c,t,row,'submit').status_code==400
    row=successful(attachments(c,t,row,[]))
    row=successful(action(c,t,row,'submit'))
    assert attachments(c,t,row,[]).status_code==409


@pytest.mark.parametrize('image_count', [1, 12])
def test_verify_rechecks_additional_image_after_review(full, image_count):
    admin, admin_token, _ = staff('Administrator', 'image-manager')
    owner, token, _ = staff('Collector', 'owner')
    reviewer, review_token, _ = staff('Verifier', 'reviewer')
    photos = [make_event_image(admin, admin_token) for _ in range(image_count)]
    row = successful(attachments(owner, token, draft(owner, token, full), photos))
    row = successful(action(owner, token, row, 'submit'))
    row = successful(action(reviewer, review_token, row, 'review', reason='Independent'))
    result = write(admin, admin_token, 'patch', BASE + 'media/' + photos[-1] + '/',
                   {'expected_version': 1, 'is_active': False})
    assert result.status_code == 200
    rejected = action(reviewer, review_token, row, 'verify', reason='Confirmed',
                      method='Call', evidence='Synthetic')
    assert rejected.status_code == 400 and 'attachments' in rejected.json()['fields']
    saved = Occurrence.objects.get(pk=row['id'])
    assert (saved.status, saved.version) == ('UNDER_REVIEW', row['version'])
    assert not Verification.objects.filter(occurrence=saved, action='verify').exists()
    assert not AuditEvent.objects.filter(target_id=saved.pk, action='event_verify').exists()


def test_media_editor_cannot_verify_after_reassignment(full):
    c,t,_=staff('Collector','owner'); a,at,_=staff('Administrator','admin'); v,vt,verifier=staff('Verifier','contributor'); other,ot,_=staff('Verifier','other')
    photo=make_event_image(a,at); row=draft(c,t,full)
    row=successful(assign(a,at,row,collector=verifier))
    row=successful(attachments(v,vt,row,[photo]))
    row=successful(assign(a,at,row))
    assert assign(a,at,row,reviewer=verifier).status_code==400
    row=successful(action(c,t,row,'submit'))
    assert action(v,vt,row,'review',reason='Former contributor').status_code==403
    assert action(other,ot,row,'review',reason='Independent').status_code==200


def test_event_page_queries_bounded_and_policy_equivalent(full):
    from datetime import date, datetime, timezone
    from django.db import connection
    from django.test.utils import CaptureQueriesContext
    from events.models import Event

    reviewer, _, user = staff('Verifier', 'perf-reviewer')
    _, _, owner = staff('Collector', 'perf-owner')
    rows = []
    for n in range(25):
        event = Event.objects.create(title=f'Perf query {n:02}', created_by=owner)
        row = Occurrence.objects.create(
            event=event, venue_id=full['venue_id'], editorial_date=date(2026, 12, 11),
            starts_at=datetime(2026, 12, 11, 18, tzinfo=timezone.utc),
            status='SUBMITTED', submitted_by=owner,
            assigned_reviewer=owner if n == 1 else None,
        )
        Price.objects.create(occurrence=row)
        rows.append(row)
    sibling = Occurrence.objects.create(event=rows[0].event)
    Price.objects.create(occurrence=sibling)
    AuditEvent.objects.create(actor=user, action='event_updated', target_id=sibling.pk)
    # The draft sibling is hidden but its contribution history still disqualifies review.
    assert reviewer.get(URL+str(sibling.pk)+'/').status_code == 404
    with CaptureQueriesContext(connection) as one_queries:
        one = reviewer.get(URL+'?search=Perf query 00')
    with CaptureQueriesContext(connection) as page_queries:
        page = reviewer.get(URL)
    assert one.status_code == page.status_code == 200
    assert one.json()['count'] == 1
    assert page.json()['count'] == 25
    assert len(page.json()['results']) == 25
    assert len(page_queries) <= 14, len(page_queries)
    # The audit history of invisible siblings must remain part of the same
    # series query without introducing an additional database round trip.
    series_queries = [q['sql'] for q in page_queries
                      if 'events_occurrence' in q['sql'] and 'accounts_auditevent' in q['sql']]
    assert len(series_queries) == 1
    assert 'GROUP BY' in series_queries[0] and 'FILTER (WHERE' in series_queries[0]
    assert len(page_queries) <= len(one_queries)+2
    results = {item['id']: item for item in page.json()['results']}
    assert results[str(rows[0].pk)]['shared_event'] is True
    assert results[str(rows[0].pk)]['can_review'] is False
    assert results[str(rows[1].pk)]['can_review'] is False
    assert results[str(rows[2].pk)]['can_review'] is True
    for row in rows:
        detail = reviewer.get(URL+str(row.pk)+'/')
        assert detail.status_code == 200
        assert results[str(row.pk)] == detail.json()


def test_search_title_venue_or_preserves_scope_and_unique_results(full):
    c,t,_ = staff('Collector','search-owner')
    other,ot,_ = staff('Collector','search-other')
    both = draft(c,t,{**full,'title':'Test venue music'})
    venue_only = draft(c,t,{**full,'title':'Independent music'})
    title_only = draft(c,t,{'title':'TEST VENUE acoustic'})
    hidden = draft(other,ot,{**full,'title':'Test venue private'})
    draft(c,t,{'title':'Unrelated draft'})
    response = c.get(URL+'?search=test%20VENUE')
    assert response.status_code == 200,response.content
    result = response.json()
    assert result['count'] == 3
    assert {row['id'] for row in result['results']} == {both['id'],venue_only['id'],title_only['id']}
    assert hidden['id'] not in {row['id'] for row in result['results']}
    filtered = c.get(URL+'?search=test%20VENUE&from=2026-12-11&to=2026-12-11')
    assert filtered.status_code == 200,filtered.content
    assert filtered.json()['count'] == 2
    assert {row['id'] for row in filtered.json()['results']} == {both['id'],venue_only['id']}



def test_search_candidate_boundary_and_broad_matches(full, monkeypatch):
    from events import api
    monkeypatch.setattr(api, 'SEARCH_CANDIDATE_LIMIT', 2)
    c,t,_ = staff('Collector','bounded-owner')
    other,ot,_ = staff('Collector','bounded-other')
    first = draft(c,t,{'title':'Concert 100%_ live'})
    second = draft(c,t,{'title':'Concert 100%_ acoustic'})
    unrelated = draft(c,t,{'title':'Concert 100AB acoustic'})
    assert c.get(URL, {'search':'100%_'}).json()['count'] == 2
    assert c.get(URL, {'search':'missing text'}).json()['count'] == 0
    third = draft(c,t,{'title':'Concert 100%_ night'})
    draft(other,ot,{'title':'Concert 100%_ private'})
    result = successful(c.get(URL, {'search':'100%_'}))
    assert result['count'] == 3
    assert {r['id'] for r in result['results']} == {first['id'],second['id'],third['id']}
    assert unrelated['id'] not in {r['id'] for r in result['results']}


def test_search_broad_venue_candidates_preserve_scope(catalog, monkeypatch):
    from events import api
    monkeypatch.setattr(api, 'SEARCH_CANDIDATE_LIMIT', 2)
    _,venue,_ = catalog
    c,t,_ = staff('Collector','venue-bound-owner')
    other,ot,_ = staff('Collector','venue-bound-other')
    venues = [Venue.objects.create(name=f'Broad search hall {n}', area=venue.area) for n in range(3)]
    expected = {draft(c,t,{'title':f'Unrelated music {n}', 'venue_id':str(v.pk)})['id'] for n,v in enumerate(venues)}
    expected.add(draft(c,t,{'title':'Broad search hall title only'})['id'])
    draft(other,ot,{'title':'Hidden draft','venue_id':str(venues[0].pk)})
    result = successful(c.get(URL, {'search':'broad SEARCH hall'}))
    assert result['count'] == 4
    assert {r['id'] for r in result['results']} == expected


def test_listing_matches_detail_without_unneeded_related_columns(full, django_assert_max_num_queries):
    c, token, _ = staff('Collector', 'listing')
    rows = [draft(c, token, full), draft(c, token, {'title': 'Nullable draft'})]
    expected = {row['id']: successful(c.get(URL + row['id'] + '/')) for row in rows}
    with django_assert_max_num_queries(12) as queries:
        result = successful(c.get(URL))
    assert {row['id']: row for row in result['results']} == expected
    sql = ' '.join(q['sql'] for q in queries.captured_queries)
    assert '"catalog_city"' not in sql
    assert '"catalog_promoter"."contact_phone"' not in sql
    assert '"catalog_mediaasset"."content"' not in sql


@pytest.mark.parametrize('populated', [False, True])
def test_create_reuses_locked_references_and_matches_detail(full, populated):
    from django.db import connection
    from catalog.models import MediaAsset

    client, token, _ = staff('Collector', 'draftqueries')
    body = {'title': 'Minimal draft'}
    if populated:
        poster = MediaAsset.objects.create(name='Test poster', kind='poster', mime_type='image/png',
                                           width=1, height=1, size_bytes=1, content=b'x', sha256='a' * 64)
        body = {**full, 'poster_id': str(poster.pk), 'price_type': 'PAID', 'amount_ugx': 15000}
    reads = []

    def observe(execute, sql, params, many, context):
        if sql.lstrip().startswith('SELECT'):
            reads.append(sql)
        return execute(sql, params, many, context)

    with connection.execute_wrapper(observe):
        created = draft(client, token, body)
    assert created == successful(client.get(URL + created['id'] + '/'))
    assert not created['shared_event'] and not created['can_review']
    catalog_reads = [sql for sql in reads if 'FROM "catalog_' in sql]
    assert len(catalog_reads) == (4 if populated else 0)
    assert all('FOR UPDATE' in sql and '"content"' not in sql for sql in catalog_reads)
    assert not any('FROM "events_price"' in sql or 'COUNT(' in sql and 'FROM "events_occurrence"' in sql
                   for sql in reads)


def test_draft_rejects_inactive_venue_ancestors(full, catalog):
    client, token, _ = staff('Collector', 'draftlocation')
    _, venue, _ = catalog
    for parent in (venue.area, venue.area.city, venue.area.city.country):
        parent.is_active = False
        parent.save(update_fields=['is_active'])
        rejected = write(client, token, 'post', URL, full)
        assert rejected.status_code == 400
        assert 'Venue location must be active.' in rejected.content.decode()
        assert not Occurrence.objects.exists()
        parent.is_active = True
        parent.save(update_fields=['is_active'])
    assert draft(client, token, full)['area_name'] == venue.area.name


def test_editorial_day_pages_preserve_scope_and_tie_order():
    from datetime import date
    from django.db import connection
    from events.models import Event

    client, _, owner = staff('Collector', 'dayowner')
    _, _, other = staff('Collector', 'dayother')
    event = Event.objects.create(title='Visible', created_by=owner)
    hidden = Event.objects.create(title='Other draft', created_by=other)
    day = date(2026, 12, 11)
    rows = Occurrence.objects.bulk_create([Occurrence(event=event, editorial_date=day) for _ in range(27)])
    Occurrence.objects.filter(event=event).update(created_at=rows[0].created_at)
    following = Occurrence.objects.create(event=event, editorial_date=date(2026, 12, 12))
    Occurrence.objects.create(event=hidden, editorial_date=day)
    Occurrence.objects.create(event=event)
    Price.objects.bulk_create([Price(occurrence=row) for row in [*rows, following]])
    endpoint = URL + '?from=2026-12-11&to=2026-12-11'
    queries = []

    def observe(execute, sql, params, many, context):
        queries.append(sql)
        return execute(sql, params, many, context)

    with connection.execute_wrapper(observe):
        first = successful(client.get(endpoint))
        second = successful(client.get(endpoint + '&page=2'))
    assert first['count'] == second['count'] == 27
    assert [r['id'] for r in first['results'] + second['results']] == sorted(str(row.pk) for row in rows)
    assert successful(client.get(URL + '?from=2026-12-11&to=2026-12-12'))['count'] == 28
    assert successful(client.get(URL + '?from=2026-12-12'))['count'] == 1
    assert successful(client.get(URL + '?to=2026-12-11'))['count'] == 27
    assert successful(client.get(URL + '?from=2026-12-12&to=2026-12-11'))['count'] == 0
    assert client.get(URL + '?from=invalid&to=invalid').status_code == 400
    assert any('"editorial_date" = %s' in sql and 'ORDER BY' in sql for sql in queries)


def test_editorial_day_page_index_is_ready():
    from django.db import connection
    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT indisvalid, indisready, pg_get_indexdef(indexrelid)
            FROM pg_index
            WHERE indrelid = 'events_occurrence'::regclass
              AND indexrelid = to_regclass('events_day_page_idx')
        """)
        result = cursor.fetchone()
    assert result and result[:2] == (True, True)
    assert 'USING btree (editorial_date, created_at DESC, id)' in result[2]


@pytest.mark.parametrize('with_media', [False, True])
def test_submission_and_verification_reuse_locked_inputs(full, with_media):
    from django.db import connection

    collector, token, _ = staff('Collector', 'submit-owner')
    reviewer, review_token, _ = staff('Verifier', 'independent-reviewer')
    if with_media:
        admin, admin_token, _ = staff('Administrator', 'image-manager')
        full.update(poster_id=make_event_image(admin, admin_token, 'poster'),
                    amount_ugx=12000, price_type='PAID')
    else:
        full.pop('promoter_id')
    row = draft(collector, token, full)
    if with_media:
        # A sibling hidden from the verifier still makes the event shared.
        sibling = Occurrence.objects.create(event_id=row['event_id'])
        Price.objects.create(occurrence=sibling)
        assert reviewer.get(URL + str(sibling.pk) + '/').status_code == 404
    reads = []

    def observe(execute, sql, params, many, context):
        if sql.lstrip().startswith('SELECT'):
            reads.append(sql)
        return execute(sql, params, many, context)

    counts = []
    for client, csrf, step, fields in [
        (collector, token, 'submit', {}),
        (reviewer, review_token, 'verify', dict(reason='Confirmed', method='Call', evidence='Synthetic')),
    ]:
        if step == 'verify':
            row = successful(action(reviewer, review_token, row, 'review', reason='Independent review'))
        reads.clear()
        with connection.execute_wrapper(observe):
            row = successful(action(client, csrf, row, step, **fields))
        assert row == successful(client.get(URL + row['id'] + '/'))
        assert row['status'] == ('SUBMITTED' if step == 'submit' else 'VERIFIED')
        assert row['shared_event'] is with_media
        assert not any('FROM "events_event"' in sql for sql in reads)
        assert not any('COUNT(' in sql and 'FROM "events_occurrence"' in sql for sql in reads)
        assert any('FOR UPDATE OF "events_occurrence"' in sql for sql in reads)
        attachment_reads = [sql for sql in reads if 'FROM "events_eventattachment"' in sql]
        assert len(attachment_reads) == 1
        assert 'FOR UPDATE OF "events_occurrence"' in attachment_reads[0]
        catalog_reads = [sql for sql in reads if 'FROM "catalog_' in sql]
        counts.append((sum('FROM "events_price"' in sql for sql in reads), len(catalog_reads)))
        assert all("FOR UPDATE" in sql for sql in catalog_reads)
        assert all('"catalog_mediaasset"."content"' not in sql for sql in reads)
    expected = (1, 4 if with_media else 2)
    assert counts == [expected, expected]


def test_page_labels_match_detail_without_loading_catalog_or_price_models(full, django_assert_max_num_queries):
    from events.models import Event
    from django.db.models.signals import post_init
    from catalog.models import MediaAsset

    client, token, _ = staff('Administrator', 'labelreader')
    poster = make_event_image(client, token, 'poster')
    row = draft(client, token, {**full, 'poster_id': poster, 'price_type': 'PAID',
                                  'amount_ugx': 35000, 'price_note': 'At entrance'})
    expected = successful(client.get(URL + row['id'] + '/'))
    assert expected['poster_name'] == 'Synthetic poster'
    loaded = []

    def record(sender, **kwargs):
        if sender in (Category, Promoter, Venue, Area, MediaAsset, Price, Event, Occurrence):
            loaded.append(sender.__name__)

    post_init.connect(record)
    try:
        for query in ({}, {'from': full['editorial_date'], 'to': full['editorial_date']}):
            with django_assert_max_num_queries(12) as queries:
                assert successful(client.get(URL, query))['results'] == [expected]
            counts = [q['sql'] for q in queries if 'COUNT(*)' in q['sql'] and 'events_occurrence' in q['sql']]
            assert len(counts) == 1
            assert 'JOIN' not in counts[0]
    finally:
        post_init.disconnect(record)
    assert loaded == []


def test_statistics_covering_index_and_scoped_counts(full):
    from django.db import connection
    from events.models import STATES

    owner, token, _ = staff('Collector', 'stats-owner')
    other, other_token, _ = staff('Collector', 'stats-other')
    editor, _, _ = staff('Editor', 'stats-editor')
    row = draft(owner, token, full)
    successful(action(owner, token, row, 'submit'))
    draft(other, other_token, {'title': 'Private outside this scope'})
    grouped = []

    def observe(execute, sql, params, many, context):
        if 'FROM "events_occurrence"' in sql:
            grouped.append(sql)
        return execute(sql, params, many, context)

    with connection.execute_wrapper(observe):
        report = successful(editor.get(URL + 'statistics/'))
    counts = {state: int(state in ('DRAFT', 'SUBMITTED')) for state, _ in STATES}
    assert report == {'active': 2, 'cancelled': 0, 'by_status': counts}
    counts['DRAFT'] = 0
    assert successful(owner.get(URL + 'statistics/')) == {
        'active': 1, 'cancelled': 0, 'by_status': counts,
    }
    assert len(grouped) == 1 and 'COUNT(*)' in grouped[0]
    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT indisvalid, indisready, pg_get_indexdef(indexrelid)
            FROM pg_index
            WHERE indrelid = 'events_occurrence'::regclass
              AND indexrelid = to_regclass('events_status_cancel_idx')
        """)
        result = cursor.fetchone()
    assert result and result[:2] == (True, True)
    assert 'USING btree (status, is_cancelled)' in result[2]


def test_paginated_general_prices_use_page_query_without_tier_fanout(full):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    client, token, _ = staff('Editor', 'price-reader')
    first = draft(client, token, full)
    source = Occurrence.objects.get(pk=first['id'])
    rows = [source] + Occurrence.objects.bulk_create([
        Occurrence(event=source.event, editorial_date=source.editorial_date) for _ in range(26)
    ])
    Price.objects.bulk_create([
        Price(occurrence=row, tier='General', kind='PAID', amount_ugx=1000 + index,
              note=f'Gate {index}', ticket_url=f'https://example.test/{index}')
        for index, row in enumerate(rows[1:], 1)
    ] + [Price(occurrence=row, tier='Balcony', kind='FREE', amount_ugx=0) for row in rows])
    expected = {str(price.occurrence_id): (price.kind, price.amount_ugx, price.note, price.ticket_url)
                for price in Price.objects.filter(tier='General')}
    for filters in ({}, {'from': full['editorial_date'], 'to': full['editorial_date']}):
        seen = {}
        for page, size in [(1, 25), (2, 2)]:
            with CaptureQueriesContext(connection) as queries:
                data = successful(client.get(URL, {**filters, 'page': page}))
            assert data['count'] == 27 and len(data['results']) == size
            for item in data['results']:
                seen[item['id']] = tuple(item[k] for k in ('price_type', 'amount_ugx', 'price_note', 'ticket_url'))
            prices = [q['sql'] for q in queries if '"events_price"' in q['sql']]
            assert len(prices) == 1 and 'JOIN "events_price"' in prices[0] and 'LIMIT' in prices[0]
        assert seen == expected


def test_listing_permission_checks_are_page_local(monkeypatch):
    from collections import Counter
    from events.models import Event

    client, _, editor = staff('Editor', 'page-editor')
    _, _, owner = staff('Collector', 'page-owner')
    for creator in (editor, owner, owner):
        event = Event.objects.create(title='Synthetic page', created_by=creator)
        Price.objects.create(occurrence=Occurrence.objects.create(event=event))
    checks = Counter()
    original = User.has_perm

    def observe(self, permission, *args, **kwargs):
        if self.pk == editor.pk:
            checks[permission] += 1
        return original(self, permission, *args, **kwargs)

    monkeypatch.setattr(User, 'has_perm', observe)
    page = successful(client.get(URL))
    assert page['count'] == 3
    assert all(row['can_edit'] for row in page['results'])
    assert sum(row['can_review'] for row in page['results']) == 2
    assert sum(row['can_repeat'] for row in page['results']) == 1
    assert checks['events.change_occurrence'] == 1
    assert checks['events.review_occurrence'] == 1

    editor.groups.set([Group.objects.get(name='Collector')])
    checks.clear()
    restricted = successful(client.get(URL))
    assert restricted['count'] == 1
    assert restricted['results'][0]['can_repeat']
    assert not restricted['results'][0]['can_review']
    assert checks['events.review_occurrence'] >= 1


@pytest.mark.parametrize('with_media', [False, True])
def test_review_and_cancel_project_labels_inside_occurrence_lock(full, with_media):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    collector, token, _ = staff('Collector', 'label-owner')
    reviewer, csrf, _ = staff('Verifier', 'label-reviewer')
    if with_media:
        admin, admin_token, _ = staff('Administrator', 'label-admin')
        full['poster_id'] = make_event_image(admin, admin_token, 'poster')
    else:
        full.pop('promoter_id')
    row = successful(action(collector, token, draft(collector, token, full), 'submit'))
    for step in ('review', 'cancel', 'restore'):
        with CaptureQueriesContext(connection) as queries:
            row = successful(action(reviewer, csrf, row, step, reason='Synthetic transition'))
        reads = [q['sql'] for q in queries if q['sql'].startswith('SELECT')]
        assert not any('FROM "catalog_' in sql for sql in reads)
        assert not any('"catalog_mediaasset"."content"' in sql for sql in reads)
        assert any('FOR UPDATE OF "events_occurrence"' in sql and 'AS "poster_name"' in sql
                   for sql in reads)
        detail = reviewer.get(URL + row['id'] + '/')
        if step == 'restore':
            # Restoration returns the occurrence to the collector's private drafts.
            assert row['status'] == 'DRAFT'
            assert detail.status_code == 404
            owner_view = successful(collector.get(URL + row['id'] + '/'))
            for key in ('category_name', 'promoter_name', 'venue_name', 'area_name', 'poster_name'):
                assert row[key] == owner_view[key]
        else:
            assert row == successful(detail)


def test_review_history_read_once_per_action_and_rechecked_for_hidden_siblings(full):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    owner, token, _ = staff('Collector', 'history-owner')
    reviewer, csrf, user = staff('Verifier', 'history-reviewer')
    row = successful(action(owner, token, draft(owner, token, full), 'submit'))
    sibling = Occurrence.objects.create(event_id=row['event_id'])
    Price.objects.create(occurrence=sibling)
    assert reviewer.get(URL + str(sibling.pk) + '/').status_code == 404
    with CaptureQueriesContext(connection) as queries:
        row = successful(action(reviewer, csrf, row, 'review', reason='Independent'))
    reads = [q['sql'] for q in queries if 'FROM "accounts_auditevent"' in q['sql']
             and 'event_updated' in q['sql']]
    assert len(reads) == 1
    assert row['can_review'] is True
    assert row == successful(reviewer.get(URL + row['id'] + '/'))

    AuditEvent.objects.create(actor=user, action='event_updated', target_id=sibling.pk)
    denied = action(reviewer, csrf, row, 'verify', reason='Checked', method='Call', evidence='Synthetic')
    assert denied.status_code == 403
    saved = Occurrence.objects.get(pk=row['id'])
    assert (saved.status, saved.version) == ('UNDER_REVIEW', row['version'])
    assert not Verification.objects.filter(occurrence=saved, action='verify').exists()
    assert not AuditEvent.objects.filter(target_id=saved.pk, action='event_verify').exists()


def test_listing_skips_history_only_when_no_row_can_be_reviewed():
    from django.db import connection
    from django.test.utils import CaptureQueriesContext
    from events.api import EventPagePaginator, page_output, scope
    from events.models import Event

    reader = User.objects.create_superuser('review-page@example.test')
    other = User.objects.create_user('other-page@example.test')
    own = Event.objects.create(title='Own', created_by=reader)
    series = Event.objects.create(title='Other', created_by=other)

    def add(event, **fields):
        row = Occurrence.objects.create(event=event, **fields)
        Price.objects.create(occurrence=row)
        return row

    excluded = [add(own), add(series, assigned_collector=reader),
                add(series, submitted_by=reader), add(series, assigned_reviewer=other)]

    def read():
        page = EventPagePaginator(scope(reader), 25).page(1)
        with CaptureQueriesContext(connection) as queries:
            results = page_output(page, reader)
        return ({row['id']: row for row in results},
                sum('accounts_auditevent' in q['sql'] for q in queries))

    results, reads = read()
    assert reads == 0
    assert len(results) == len(excluded)
    assert not any(row['can_review'] for row in results.values())
    assert results[str(excluded[1].pk)]['shared_event']

    candidate = add(series, assigned_reviewer=reader)
    results, reads = read()
    assert reads == 1
    assert results[str(candidate.pk)]['can_review']
    AuditEvent.objects.create(actor=reader, action='event_updated', target_id=excluded[1].pk)
    results, reads = read()
    assert reads == 1
    assert not results[str(candidate.pk)]['can_review']
