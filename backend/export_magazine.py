"""Offline internal export: verified bundle -> HTML, fixed-page PNG/PDF and caption.
Requires existing backend dependencies, locked admin Playwright and pdfinfo.
"""
import argparse
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from PIL import Image
from editorial.layout import read_bundle, render_html, require
from editorial.snapshot_contract import SnapshotConflict, canonical_bytes

WORKER = Path(__file__).resolve().parents[1] / 'apps/admin-web/scripts/export-magazine.mjs'
MAX_OUTPUT_BYTES = 256 * 1024 * 1024


def single_line(value):
    return ' '.join(value.split())


def caption(doc):
    issue = doc['issue']
    by_id = {e['occurrence_id']: e for e in doc['events']}
    lines = ['INTERNAL EDITORIAL PREVIEW — NOT FOR DISTRIBUTION',
             f"MUKYAKAZZE | Issue {issue['number']} | {issue['week_start']} – {issue['week_end']}",
             single_line(doc['picks']['title'])]
    for key in doc['picks']['occurrence_ids']:
        e = by_id[key]
        start = datetime.fromisoformat(e['starts_at'])
        when = start.strftime('%H:%M') + (' (next day)' if start.date().isoformat() > e['editorial_date'] else '')
        prices = []
        for p in e['prices']:
            kind, amount = p['kind'], p['amount_ugx']
            text = {'FREE':'FREE', 'UNKNOWN':'Price unknown', 'CONDITIONAL_FREE':'Conditional free'}.get(kind)
            if kind == 'PAID':
                text = f'UGX {amount:,}'
            require(text is not None, 'Unsupported price kind.')
            prices.append(single_line(p['tier'])+': '+text+(' ('+single_line(p['note'])+')' if p['note'] else ''))
        disclosures = (' | CURATOR INVOLVED' if e['curator_playing'] else '') + (' | PAID FEATURE' if e['paid_feature'] else '')
        lines.append(f"{e['rank']}. {single_line(e['title'])} | {e['editorial_date']} {when} | {single_line(e['venue']['name'])} | {'; '.join(prices) or 'Price unknown'}{disclosures}")
    lines.append('Coming Up: unverified editorial teasers; check sources before distribution.' if doc['coming_up'] else 'Check event details with the venue before travelling.')
    return ('\n'.join(lines)+'\n').encode('utf-8')


def run(*args, timeout=300):
    return subprocess.run(args, check=True, timeout=timeout, capture_output=True, text=True, encoding='utf-8', env={**os.environ,'LC_ALL':'C'})


def check_outputs(stage):
    geometry = json.loads((stage/'geometry.json').read_text(encoding='utf-8'))
    pages = geometry['pages']
    count = len(pages)
    require(5 <= count <= 60 and geometry['requests']==geometry['errors']==0, 'Invalid renderer evidence.')
    for i, page in enumerate(pages, 1):
        require(page == dict(page=i,width=1080,height=1350,scrollWidth=1080,scrollHeight=1350,overflow=False), 'Invalid page geometry.')
        with Image.open(stage/f'page-{i:02}.png', formats=('PNG',)) as image:
            require(image.format=='PNG' and image.size==(1080,1350), 'Invalid PNG dimensions.')
            image.verify()
    pdf = stage/'magazine.pdf'
    info = run('pdfinfo','-f','1','-l',str(count),str(pdf),timeout=30).stdout
    require(re.search(r'^Pages:\s+(\d+)\s*$', info, re.M) is not None and int(re.search(r'^Pages:\s+(\d+)\s*$', info, re.M)[1]) == count, 'PDF page count mismatch.')
    sizes = re.findall(r'^Page\s+(\d+)\s+size:\s+([\d.]+) x ([\d.]+) pts', info, re.M)
    require(len(sizes)==count and all(int(n)==i and abs(float(w)-810)<=1 and abs(float(h)-1012.5)<=1 for i,(n,w,h) in enumerate(sizes,1)), 'PDF page dimensions mismatch.')
    names = {'magazine.html','magazine.pdf','caption.txt','geometry.json'} | {f'page-{i:02}.png' for i in range(1,count+1)}
    require({p.name for p in stage.iterdir()}==names, 'Unexpected export file.')
    total = sum((stage/name).stat().st_size for name in names)
    require(total <= MAX_OUTPUT_BYTES, 'Output size limit exceeded.')
    files = []
    for name in sorted(names):
        path = stage/name
        with path.open('rb') as stream:
            digest = sha256()
            for chunk in iter(lambda:stream.read(1024*1024),b''):
                digest.update(chunk)
        files.append({'path':name,'sha256':digest.hexdigest(),'size_bytes':path.stat().st_size})
    return geometry, files


def export(bundle, expected_digest, destination, *, publication_candidate=False):
    # The caller supplies a digest from trusted custody. No server data is accessed.
    if destination.exists():
        raise FileExistsError('Output directory already exists')
    with bundle.open('rb') as stream:
        compiled, assets = read_bundle(stream, expected_digest)
    html = render_html(compiled, assets, publication_candidate=publication_candidate)
    with tempfile.TemporaryDirectory(prefix='muk-export-', dir=destination.parent) as tmp:
        stage = Path(tmp)
        (stage/'magazine.html').write_bytes(html)
        (stage/'caption.txt').write_bytes(caption(compiled['snapshot']))
        try:
            run('node',str(WORKER),str(stage),timeout=300)
        except subprocess.CalledProcessError as exc:
            # Only report the page index/dimensions, never editorial text or paths.
            fit = re.search(r'Page-fit gate failed: page \d+, [\d.]+x[\d.]+',exc.stderr or '')
            raise SnapshotConflict(fit[0] if fit else 'Offline browser export failed.') from None
        geometry, files = check_outputs(stage)
        purpose = 'CONTROLLED_PUBLICATION_CANDIDATE' if publication_candidate else 'INTERNAL_EDITORIAL_PREVIEW'
        manifest = {'schema':'mukyakazze.magazine.export/1','purpose':purpose,
                    'bundle_sha256':expected_digest,'snapshot_sha256':compiled['sha256'],
                    'page_count':len(geometry['pages']),'browser':geometry['browser'],'files':files}
        (stage/'manifest.json').write_bytes(canonical_bytes(manifest))
        # Exclusive destination; no success marker or partial files retained on ordinary failure.
        destination.mkdir(mode=0o700)
        try:
            for p in sorted(stage.iterdir(),key=lambda p:p.name=='manifest.json'):
                p.chmod(0o600)
                shutil.move(str(p), destination/p.name)
        except BaseException:
            shutil.rmtree(destination)
            raise
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bundle',type=Path)
    parser.add_argument('destination',type=Path)
    parser.add_argument('--bundle-sha256',required=True)
    parser.add_argument('--publication-candidate', action='store_true')
    args = parser.parse_args()
    os.umask(0o077)
    try:
        manifest = export(args.bundle,args.bundle_sha256,args.destination, publication_candidate=args.publication_candidate)
        print(json.dumps({'page_count':manifest['page_count'],'snapshot_sha256':manifest['snapshot_sha256'],'browser':manifest['browser']}))
    except SnapshotConflict as exc:
        parser.exit(1,'Export refused: '+str(exc)+'\n')
    except (OSError,ValueError,subprocess.SubprocessError) as exc:
        parser.exit(1,'Export failed: '+type(exc).__name__+'\n')


if __name__=='__main__':
    main()
