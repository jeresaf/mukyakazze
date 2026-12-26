"""Offline, internal HTML layout candidate from a verified frozen bundle.

No DB, URL retrieval, filesystem paths from content, scripts or publication.
"""
import base64
from datetime import date, datetime
from hashlib import sha256
from html import escape
from io import BytesIO
import json
import re
from zipfile import BadZipFile, ZipFile, ZIP_STORED
from uuid import UUID

from PIL import Image

from .bundle_contract import BUNDLE_SCHEMA, MAX_ASSETS, MAX_ASSET_BYTES, MAX_MEDIA_BYTES
from .snapshot_contract import SCHEMA_VERSION, MAX_SNAPSHOT_BYTES, SnapshotConflict, canonical_bytes, envelope

MAX_ARCHIVE_BYTES = MAX_MEDIA_BYTES + MAX_SNAPSHOT_BYTES + 2 * 1024 * 1024
MAX_HTML_BYTES = 32 * 1024 * 1024
PURPOSE = 'INTERNAL_EDITORIAL_PREVIEW'


def require(condition, message):
    if not condition:
        raise SnapshotConflict(message)


def read_bundle(stream, expected_sha256):
    """Validate a locally supplied archive without extracting members to disk.

    The expected archive digest must come from trusted custody, not the archive.
    A digest is not a signature or independent publication approval.
    """
    try:
        stream.seek(0, 2)
        require(0 < stream.tell() <= MAX_ARCHIVE_BYTES, 'Bundle size limit exceeded.')
        stream.seek(0)
        digest = sha256()
        for block in iter(lambda: stream.read(1024*1024), b''):
            digest.update(block)
        require(digest.hexdigest() == expected_sha256, 'Bundle digest mismatch.')
        stream.seek(0)
        with ZipFile(stream) as archive:
            members = archive.infolist()
            names = [x.filename for x in members]
            require(len(names) <= MAX_ASSETS+2 and len(names) == len(set(names)), 'Invalid bundle inventory.')
            require(all(x.compress_type == ZIP_STORED and not x.flag_bits & 1 and not x.is_dir()
                        and x.file_size == x.compress_size for x in members), 'Unsupported bundle member.')
            require(archive.getinfo('snapshot.json').file_size <= MAX_SNAPSHOT_BYTES+256
                    and archive.getinfo('manifest.json').file_size <= 1024*1024, 'Metadata limit exceeded.')
            raw = archive.read('snapshot.json'); compiled = json.loads(raw)
            doc = compiled['snapshot']
            require(raw == canonical_bytes(compiled) and compiled == envelope(doc)
                    and doc['schema'] == SCHEMA_VERSION and doc['purpose'] == PURPOSE, 'Invalid snapshot contract.')
            descriptors = doc['media']
            require(isinstance(descriptors, list) and len(descriptors) <= MAX_ASSETS, 'Invalid media inventory.')
            seen = set(); expected = []; total = 0
            for asset in descriptors:
                key = asset['id']; size = asset['size_bytes']; mime = asset['mime_type']
                require(str(UUID(key)) == key and key not in seen and type(size) is int
                        and 0 < size <= MAX_ASSET_BYTES and mime in ('image/png', 'image/jpeg'), 'Invalid media descriptor.')
                seen.add(key); total += size
                path = 'media/'+key+('.png' if mime == 'image/png' else '.jpg')
                require(archive.getinfo(path).file_size == size, 'Media size mismatch.')
                expected.append({'path':path, 'id':key, 'sha256':asset['sha256'], 'size_bytes':size})
            require(total <= MAX_MEDIA_BYTES, 'Media limit exceeded.')
            expected.sort(key=lambda x:x['path'])
            manifest = {'schema':BUNDLE_SCHEMA,'purpose':PURPOSE,'snapshot_sha256':compiled['sha256'],'assets':expected}
            require(archive.read('manifest.json') == canonical_bytes(manifest)
                    and names == ['snapshot.json','manifest.json']+[x['path'] for x in expected], 'Bundle inventory mismatch.')
            assets = {}
            by_id = {x['id']:x for x in descriptors}
            for item in expected:
                data = archive.read(item['path']); key = item['id']; asset = by_id[key]
                require(sha256(data).hexdigest() == item['sha256'], 'Media digest mismatch.')
                expected_format = 'PNG' if asset['mime_type'] == 'image/png' else 'JPEG'
                with Image.open(BytesIO(data), formats=(expected_format,)) as image:
                    require(image.format == expected_format
                            and image.size == (asset['width'],asset['height'])
                            and 0 < image.width*image.height <= 12_000_000
                            and getattr(image,'n_frames',1)==1, 'Invalid image format or dimensions.')
                    image.verify()
                assets[key] = data
            return compiled, assets
    except (KeyError, TypeError, ValueError, OSError, BadZipFile, RuntimeError, Image.DecompressionBombError) as exc:
        if isinstance(exc, SnapshotConflict):
            raise
        raise SnapshotConflict('Invalid internal magazine bundle.') from exc


CSS = '''
*{box-sizing:border-box}body{margin:0;background:#292929;color:#0E0E0E;font:24px Archivo,Arial,sans-serif}
.page{width:1080px;min-height:1350px;margin:28px auto;background:#F4F1EA;display:flex;flex-direction:column;overflow-wrap:anywhere;break-after:page}
.page:last-child{break-after:auto}.dark{background:#0E0E0E;color:#F4F1EA}.feature{background:#E4002B;color:white}
.strip,footer{padding:18px 40px;display:flex;justify-content:space-between;gap:24px;font:700 16px 'JetBrains Mono',monospace;letter-spacing:.06em}
.strip{background:#0E0E0E;color:#FFD400}.dark .strip{background:#FFD400;color:#0E0E0E}footer{margin-top:auto;border-top:2px solid currentColor}
.content{padding:24px 40px 36px}h1,h2,h3,p{margin:0 0 12px}h1,h2,h3{font-family:Anton,'Arial Narrow',Arial,sans-serif;font-weight:900;line-height:1.05}
h1{font-size:92px;letter-spacing:-.045em}h2{font-size:42px}h3{font-size:28px}.masthead{font-size:110px;color:var(--accent);margin-bottom:20px}
.tagline{font-weight:900;border-top:3px solid;padding-top:16px;margin-bottom:36px}.cover-body{display:grid;grid-template-columns:340px 1fr;gap:32px}
.cover-body img{width:100%;height:650px;object-fit:contain}.cover-body h2{color:var(--accent)}.cover-body article{margin-bottom:32px}
.curator{display:grid;grid-template-columns:180px 1fr;gap:24px;margin:20px 0 28px}.curator img{width:180px;height:180px;object-fit:cover}
.pick{display:grid;grid-template-columns:90px 1fr 255px;gap:16px;border-top:2px solid;padding:8px 0}.rank{font-size:56px;font-weight:900}.pick h3{font-size:25px;margin-bottom:5px}.pick p{margin:0;line-height:1.2}.pick .small{font-size:17px}.pick .chip{font-size:13px;margin-bottom:4px}.small{font-size:18px}.chip{display:inline-block;background:#FFD400;color:#0E0E0E;font:bold 15px monospace;padding:4px 8px;margin:0 5px 7px 0}
.grid{display:grid;grid-template-columns:145px repeat(5,minmax(0,1fr));gap:6px;margin:24px 0}.grid>div{padding:10px;min-width:0;background:#202020}.grid .scene{background:#FFD400;color:#0E0E0E;font-weight:900}.grid .slot{border-bottom:2px solid #FFD400;background:none;color:#FFD400}.grid .cell{border-top:5px solid var(--category);font-size:18px}.grid .empty{border:1px dashed #444;background:none}.grid .star{color:#FFD400}
.week{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px 22px}
.week-continuation h1{font-size:72px}
.listing{border-top:2px solid;padding:8px 0}.listing h3{font-size:25px;margin-bottom:6px}
.listing .chip{margin-bottom:4px}.listing p{margin:0 0 6px;line-height:1.2}
.listing p:empty{display:none}.listing p:last-child{margin-bottom:0}
.partner{background:#FFF3B0}.tips,.teasers{display:grid;grid-template-columns:1fr 1fr;gap:24px;margin:24px 0}.tips article{border-top:3px solid;padding:16px 0}.teasers article{background:#1C1C1C;color:#F4F1EA;padding:16px}.sponsor{background:#0E0E0E;color:#FFD400;padding:20px;display:flex;gap:24px;align-items:center}.sponsor img{width:160px;height:100px;object-fit:contain}.warning{font:700 15px monospace}
@page{size:1080px 1350px;margin:0}@media print{body{background:none}.page{margin:0}}
'''


def esc(value):
    return escape(str(value), quote=True)


def colour(value):
    require(isinstance(value,str) and re.fullmatch(r'#[0-9a-fA-F]{6}', value), 'Invalid layout colour.')
    return value


def price_text(event):
    result = []
    for price in event['prices']:
        kind, amount = price['kind'], price['amount_ugx']
        if kind == 'FREE':
            require(type(amount) is int and amount == 0, 'Invalid free price.')
            label = 'FREE'
        elif kind == 'PAID':
            require(type(amount) is int and amount > 0, 'Invalid paid price.')
            label = f'UGX {amount:,}'
        elif kind in ('UNKNOWN','CONDITIONAL_FREE'):
            require(amount is None, 'Invalid unspecified price.')
            label = 'Price unknown' if kind == 'UNKNOWN' else 'Conditional free'
        else:
            raise SnapshotConflict('Unsupported price kind.')
        result.append(esc(price['tier'])+': '+label+(' · '+esc(price['note']) if price['note'] else ''))
    return '<br>'.join(result) or 'Price unknown'


def schedule(event):
    start = datetime.fromisoformat(event['starts_at'])
    end = datetime.fromisoformat(event['ends_at']) if event['ends_at'] else None
    editorial = date.fromisoformat(event['editorial_date'])
    def label(t):
        return t.strftime('%H:%M')+(' (next day)' if t.date()>editorial else '')
    return esc(editorial.isoformat()+' · '+label(start)+('–'+label(end) if end else ''))


def render_html(compiled, assets, *, publication_candidate=False):
    """Render only verified bundle data. Dynamic content is never raw HTML/CSS."""
    try:
        doc = compiled['snapshot']; issue = doc['issue']; cover = doc['cover']; picks = doc['picks']; feature = doc['feature']
        require(compiled == envelope(doc) and doc['schema']==SCHEMA_VERSION and doc['purpose']==PURPOSE,'Invalid layout snapshot.')
        by_id = {x['occurrence_id']:x for x in doc['events']}; descriptors = {x['id']:x for x in doc['media']}
        require(len(by_id)==len(doc['events'])<=500 and len(doc['picks']['occurrence_ids'])==7 and len(set(picks['occurrence_ids']))==7,'Invalid roster.')
        require([by_id[key]['rank'] for key in picks['occurrence_ids']]==list(range(1,8)),'Invalid ranked picks.')
        def img(key):
            asset = descriptors[key]; data = assets[key]
            require(asset['mime_type'] in ('image/png','image/jpeg') and sha256(data).hexdigest()==asset['sha256'],'Invalid embedded asset.')
            return '<img alt="'+esc(asset['alt_text'])+'" src="data:'+asset['mime_type']+';base64,'+base64.b64encode(data).decode('ascii')+'">'
        def badges(e):
            return '<span class="chip">'+esc(e['category']['name'])+'</span>'+('<span class="chip">BUGY INVOLVED · DISCLOSED</span>' if e['curator_playing'] else '')+('<span class="chip">PARTNER</span>' if e['paid_feature'] else '')
        def event_meta(e):
            return schedule(e)+'<br>'+esc(e['venue']['name'])+' · '+esc(e['venue']['area'])+'<br>'+price_text(e)
        pages=[]; week=esc(issue['week_start']+' – '+issue['week_end'])
        def page(title, body, theme='', style=''):
            footer = 'CONTROLLED MAGAZINE EDITION' if publication_candidate else 'INTERNAL EDITORIAL PREVIEW · NOT FOR DISTRIBUTION'
            pages.append(f'<section class="page {theme}" style="{style}"><header class="strip"><span>MUKYAKAZZE · {week}</span><span>ISSUE {esc(issue["number"])} · {len(pages)+1:02}</span></header><main class="content">{title}{body}</main><footer><span>{footer}</span><span>{len(pages)+1:02}</span></footer></section>')
        headlines=''.join('<article><h3>'+esc(x['title'])+'</h3><p>'+esc(x['body'])+'</p></article>' for x in cover['lines'])
        page('<h1 class="masthead">MUKYAKAZZE</h1><p class="tagline">WHAT’S ON · WHERE · WHEN</p>', '<div class="cover-body"><div><h2>INSIDE THIS WEEK</h2>'+headlines+'</div><div>'+img(cover['photo_id'])+'<h2>'+esc(cover['name'])+'</h2><p>'+esc(cover['subtitle'])+'</p></div></div><p class="small">'+esc(doc['contacts']['website_label'])+' · '+esc(doc['contacts']['whatsapp_label'])+'</p>', 'dark','--accent:'+colour(cover['accent']))
        rows=[]
        for key in picks['occurrence_ids']:
            e=by_id[key]; rows.append(f'<article class="pick"><span class="rank">{e["rank"]:02}</span><div>{badges(e)}<h3>{esc(e["title"])}</h3><p class="small"><b>WHY GO:</b> {esc(e["why_go"])}</p></div><p class="small">{event_meta(e)}</p></article>')
        page('<h1>'+esc(picks['title'])+'</h1>','<div class="curator">'+img(cover['headshot_id'])+'<div><p>'+esc(picks['intro'])+'</p><b>'+esc(picks['byline'])+'</b></div></div>'+''.join(rows))
        grid=doc['night_grid']; slots=grid['slots']; require(len(slots)==5,'Invalid Night Grid slots.')
        groups={}
        for p in grid['placements']:
            e=by_id[p['occurrence_id']]; require(e['category']['id']==p['category_id'],'Grid category mismatch.')
            require(type(p['slot']) is int and type(p['span']) is int and 0<=p['slot']<5 and 1<=p['span']<=5-p['slot'],'Invalid grid placement.')
            groups.setdefault(p['category_id'],[]).append((p,e))
        cells=['<div></div>']+['<div class="slot">'+esc(x)+'</div>' for x in slots]
        require(0<len(groups)<=8,'Invalid grid category count.')
        for group in sorted(groups.values(),key=lambda g:(g[0][1]['category']['order'],g[0][1]['category']['name'],g[0][0]['category_id'])):
            cells.append('<div class="scene">'+esc(group[0][1]['category']['name'])+'</div>'); cursor=0
            for p,e in sorted(group,key=lambda x:x[0]['slot']):
                require(p['slot']>=cursor,'Grid collision.')
                cells.extend(['<div class="empty"></div>']*(p['slot']-cursor))
                cells.append(f'<div class="cell" style="grid-column:span {p["span"]};--category:{colour(e["category"]["colour"])}">'+('<span class="star">★ </span>' if e['rank'] else '')+esc(e['title'])+'<br>'+esc(e['venue']['name'])+'</div>'); cursor=p['slot']+p['span']
            cells.extend(['<div class="empty"></div>']*(5-cursor))
        page('<h1>'+esc(date.fromisoformat(grid['day']).strftime('%A').upper())+' NIGHT</h1>','<p>THE GRID · '+esc(grid['day'])+' · 6PM TILL LATE</p><div class="grid">'+''.join(cells)+'</div><p>★ CURATOR’S PICK · CHECK WITH THE VENUE BEFORE YOU GO</p>','dark')
        events=doc['events']
        for offset in range(0,len(events),10):
            listings=[]
            for e in events[offset:offset+10]:
                listings.append('<article class="listing'+(' partner' if e['paid_feature'] else '')+'">'+badges(e)+'<h3>'+esc(e['title'])+(' ★' if e['rank'] else '')+'</h3><p class="small">'+event_meta(e)+'</p><p class="small">'+esc(e['description'])+'</p></article>')
            page('<h1>THE FULL WEEK'+(' · CONT.' if offset else '')+'</h1>','<p>PRICES IN UGX</p><div class="week">'+''.join(listings)+'</div><p class="small">GET LISTED · '+esc(doc['contacts']['submission_contact'])+'</p>', 'week-continuation' if offset else '')
        tips=''.join('<article><h3>'+esc(t['title'])+'</h3><p>'+esc(t['body'])+'</p></article>' for t in feature['tips'])
        sponsor=feature['sponsor']; sponsor_html='<div class="sponsor">'+img(sponsor['logo_id'])+'<span>SPONSOR · '+esc(sponsor['name'])+'</span></div>' if sponsor else ''
        teasers=doc['coming_up']; require(len(teasers)<=30 and all(t['verification_status']=='UNVERIFIED_EDITORIAL_TEASER' for t in teasers),'Invalid teaser contract.')
        def upcoming(rows, heading=True):
            return ('<h2>COMING UP</h2>' if heading else '')+'<p class="warning">UNVERIFIED EDITORIAL TEASERS</p><div class="teasers">'+''.join('<article><p class="small">'+esc(t['date'])+' · '+esc(t['category'])+'</p><h3>'+esc(t['name'])+'</h3><p>'+esc(t['place'])+'</p></article>' for t in rows)+'</div>'
        page('<h1>'+esc(feature['title'])+'</h1><h2>'+esc(feature['subtitle'])+'</h2>','<p>'+esc(feature['kicker'])+'</p><div class="tips">'+tips+'</div>'+sponsor_html+(upcoming(teasers[:4]) if teasers else ''),'feature')
        for offset in range(4,len(teasers),8):
            page('<h1>COMING UP · CONT.</h1>',upcoming(teasers[offset:offset+8], heading=False),'feature')
        # No dynamic text in CSS or script; style attributes contain only validated colours and integer spans.
        title = 'MUKYAKAZZE controlled edition' if publication_candidate else 'MUKYAKAZZE internal preview'
        html='<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=1080"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data:; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'"><title>'+title+'</title><style>'+CSS+'</style></head><body>'+''.join(pages)+'</body></html>'
        result=html.encode('utf-8'); require(len(result)<=MAX_HTML_BYTES,'HTML layout exceeds size limit.')
        return result
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        if isinstance(exc, SnapshotConflict):
            raise
        raise SnapshotConflict('Invalid magazine layout content.') from exc
