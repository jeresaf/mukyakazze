from copy import deepcopy
from hashlib import sha256
from io import BytesIO
from uuid import UUID
from zipfile import ZipFile, ZIP_DEFLATED

import pytest
from PIL import Image
from editorial.bundle_contract import build_bundle, member
from editorial.layout import read_bundle, render_html
from editorial.snapshot_contract import SCHEMA_VERSION, SnapshotConflict, envelope


def fixture():
    output = BytesIO(); Image.new('RGB',(20,20),'yellow').save(output,'PNG'); data=output.getvalue()
    photo, head = (str(UUID(int=n)) for n in (1,2))
    asset = dict(mime_type='image/png',size_bytes=len(data),sha256=sha256(data).hexdigest(),width=20,height=20,alt_text='Synthetic image',version=1)
    events=[]
    for n in range(1,8):
        events.append(dict(occurrence_id=str(UUID(int=10+n)),occurrence_version=1,rank=n,title=f'Event {n}',description='A synthetic description',editorial_date='2026-12-11',starts_at='2026-12-12T00:30:00+03:00',ends_at=None,category=dict(id='music',name='Music',colour='#FFD400',order=1),venue=dict(name='Venue',area='Area'),prices=[dict(tier='General',kind='UNKNOWN',amount_ugx=None,note='',ticket_url='https://example.test/never-fetch')],why_go='Synthetic recommendation',curator_playing=n==1,paid_feature=n==2))
    doc=dict(schema=SCHEMA_VERSION,purpose='INTERNAL_EDITORIAL_PREVIEW',issue=dict(number=1,version=7,week_start='2026-12-10',week_end='2026-12-16'),cover=dict(accent='#FFD400',name='Synthetic cover',subtitle='Subtitle',lines=[dict(title='Headline',body='Body')]*3,photo_id=photo,headshot_id=head),picks=dict(title="BUGY'S PICKS",byline='Curator',intro='Intro',occurrence_ids=[e['occurrence_id'] for e in events]),events=events,night_grid=dict(day='2026-12-11',slots=['6PM','8PM','10PM','MIDNIGHT','2AM+'],placements=[dict(occurrence_id=events[0]['occurrence_id'],category_id='music',slot=3,span=2)]),feature=dict(title='FEATURE',subtitle='Guide',kicker='Tips',tips=[dict(title='Plan ahead',body='Check dates')],sponsor=None),contacts=dict(website_label='Public website',whatsapp_label='Public channel',submission_contact='Public submissions'),coming_up=[dict(date='2026-12-17',name='Next event',place='Venue',category='Music',verification_status='UNVERIFIED_EDITORIAL_TEASER')],media=[dict(asset,id=photo,kind='cover'),dict(asset,id=head,kind='photo')])
    return doc,{photo:data,head:data}


def packed(doc,assets):
    f,digest=build_bundle(envelope(doc),lambda a:assets[a['id']])
    with f: return f.read(),digest


def test_bundle_to_layout_deterministic_and_complete():
    doc, assets=fixture(); raw,digest=packed(doc,assets)
    a,b=read_bundle(BytesIO(raw),digest)
    result=render_html(a,b)
    assert result==render_html(a,b) and b==assets
    assert result.count(b'<section class="page')==5
    for fragment in (b'MUKYAKAZZE',b'BUGY&#x27;S PICKS',b'FRIDAY NIGHT',b'THE FULL WEEK',b'FEATURE',b'COMING UP',b'UNVERIFIED EDITORIAL TEASERS',b'00:30 (next day)',b'Price unknown',b'BUGY INVOLVED',b'PARTNER',b'grid-column:span 2',b'NOT FOR DISTRIBUTION'):
        assert fragment in result, fragment
    assert b'https://example.test/never-fetch' not in result
    assert result.count(b'data:image/png;base64,')==2


def test_escape_editorial_markup_and_reject_css_injection():
    doc, assets=fixture(); doc['events'][0]['title']='<script>alert(1)</script>'
    result=render_html(envelope(doc),assets)
    assert b'<script>' not in result and b'&lt;script&gt;' in result
    doc['cover']['accent']='#FFD400; background:url(https://example.test)'
    with pytest.raises(SnapshotConflict): render_html(envelope(doc),assets)


def test_reject_wrong_archive_digest():
    doc,assets=fixture(); raw,digest=packed(doc,assets)
    with pytest.raises(SnapshotConflict): read_bundle(BytesIO(raw),'0'*64)


@pytest.mark.parametrize('mode',['extra','duplicate','compressed','corrupted'])
def test_reject_unsafe_or_tampered_archive(mode):
    doc,assets=fixture(); raw,digest=packed(doc,assets); dest=BytesIO()
    with ZipFile(BytesIO(raw)) as original, ZipFile(dest,'w') as out:
        for path in original.namelist():
            data=original.read(path)
            if mode=='corrupted' and path.startswith('media/'): data=b'x'*len(data)
            if mode=='compressed' and path=='snapshot.json': out.writestr(path,data,compress_type=ZIP_DEFLATED)
            else: member(out,path,data)
        if mode=='extra': member(out,'../escape',b'x')
        if mode=='duplicate':
            with pytest.warns(UserWarning): member(out,'snapshot.json',b'x')
    content=dest.getvalue()
    with pytest.raises(SnapshotConflict): read_bundle(BytesIO(content),sha256(content).hexdigest())


def test_reject_wrong_image_dimensions():
    doc,assets=fixture(); doc['media'][0]['width']=21
    raw,digest=packed(doc,assets)
    with pytest.raises(SnapshotConflict): read_bundle(BytesIO(raw),digest)


def test_reject_grid_collision():
    doc,assets=fixture(); doc['night_grid']['placements'].append(deepcopy(doc['night_grid']['placements'][0]))
    with pytest.raises(SnapshotConflict): render_html(envelope(doc),assets)


def test_week_and_teaser_continuations():
    doc,assets=fixture()
    for n in range(7,20):
        row=deepcopy(doc['events'][0]); row.update(occurrence_id=str(UUID(int=30+n)),rank=None,title=f'Extra event {n}'); doc['events'].append(row)
    doc['coming_up']*=13
    result=render_html(envelope(doc),assets)
    assert result.count(b'THE FULL WEEK')==2 and result.count(b'COMING UP')==3
    assert b'Extra event 19' in result


def test_all_price_types_preserved():
    doc,assets=fixture()
    doc['events'][0]['prices']=[dict(tier='General',kind='FREE',amount_ugx=0,note='',ticket_url=''),dict(tier='VIP',kind='PAID',amount_ugx=20000,note='',ticket_url=''),dict(tier='Early',kind='CONDITIONAL_FREE',amount_ugx=None,note='Before 8 PM',ticket_url='')]
    result=render_html(envelope(doc),assets)
    assert b'General: FREE' in result and b'VIP: UGX 20,000' in result and 'Early: Conditional free · Before 8 PM'.encode() in result


def test_cli_no_overwrite(tmp_path, monkeypatch):
    import sys
    from render_magazine import main
    doc,assets=fixture(); raw,digest=packed(doc,assets)
    source=tmp_path/'input.zip'; source.write_bytes(raw); dest=tmp_path/'preview.html'
    monkeypatch.setattr(sys,'argv',['render_magazine',str(source),str(dest),'--bundle-sha256',digest])
    main(); before=dest.read_bytes()
    with pytest.raises(SystemExit) as exc: main()
    assert exc.value.code==1 and dest.read_bytes()==before
