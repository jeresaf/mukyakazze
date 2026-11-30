"""Fixed-page qualification for synthetic browser output and bounded continuation fixtures."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic
from uuid import UUID

from PIL import Image, ImageChops, ImageStat

from editorial.snapshot_contract import SnapshotConflict
from export_magazine import export
from test_magazine_layout import fixture, packed


def inspect_pdf(path, page_count):
    output = subprocess.check_output(['pdfinfo', '-f', '1', '-l', str(page_count), path], text=True)
    assert int(re.search(r'^Pages:\s+(\d+)', output, re.M)[1]) == page_count
    sizes = re.findall(r'^Page\s+\d+ size:\s+(\d+(?:\.\d+)?) x (\d+(?:\.\d+)?) pts', output, re.M)
    assert len(sizes) == page_count and all(abs(float(w) - 810) < .6 and abs(float(h) - 1012.5) < .6 for w, h in sizes)
    text = subprocess.check_output(['pdftotext', '-layout', path, '-'], text=True, encoding='utf-8')
    pages = [page for page in text.split('\f') if page.strip()]
    assert len(pages) == page_count and all('MUKYAKAZZE' in page and 'EDITION' in page for page in pages)
    return text


def inspect_png(path):
    with Image.open(path) as image:
        assert image.format == 'PNG' and image.size == (1080, 1350)
        data = image.convert('RGB')
        extrema = data.getextrema()
        # Reject blank pages and nearly monochrome/corrupt captures.
        assert all(upper - lower >= 100 for lower, upper in extrema)
        assert min(ImageStat.Stat(data.resize((54, 68))).stddev) >= 10
        return data


def generate(work, name, count, *, teasers=1):
    doc, media = fixture()
    for index in range(len(doc['events']), count):
        item = deepcopy(doc['events'][0])
        item.update(occurrence_id=str(UUID(int=10000 + index)), rank=None,
                    title=f'Café Noël — programme {index + 1:03}', why_go='')
        doc['events'].append(item)
    upcoming = doc['coming_up'][0]
    doc['coming_up'] = [{**upcoming, 'name': f'Après minuit — programme {index + 1:02}'} for index in range(teasers)]
    raw, digest = packed(doc, media)
    bundle, target = work / f'{name}.zip', work / name
    bundle.write_bytes(raw)
    started = monotonic()
    manifest = export(bundle, digest, target, publication_candidate=True)
    return target, manifest, round(monotonic() - started, 3)


def qualify(root):
    report = {'dimensions_px': [1080, 1350], 'dimensions_pt': [810, 1012.5],
              'image_tolerance': {'mean_channel_delta': 0.1, 'maximum_changed_fraction': .002},
              'browser_editions': [], 'profiles': {}}
    browser = json.loads((root / 'browser.json').read_text())
    for edition in browser['editions']:
        revision = edition['revision']
        png = root / f'{revision}-page-01.png'
        text = inspect_pdf(root / f'{revision}-magazine.pdf', 6)
        assert 'Nuit du Café' in text and 'MUSIQUE' in text.upper()
        inspect_png(png).save(root / f'reference-browser-r{revision}.png')
        report['browser_editions'].append({'revision': revision, 'pages': 6})
    with TemporaryDirectory(prefix='visual-', dir=root.parent) as temp:
        work = Path(temp)
        first, _, _ = generate(work, 'reference', 7)
        for name, events, teasers, pages in [('minimum', 7, 1, 5), ('typical', 24, 1, 7), ('content_ceiling', 500, 30, 58)]:
            target, manifest, seconds = generate(work, name, events, teasers=teasers)
            assert manifest['page_count'] == pages
            text = inspect_pdf(target / 'magazine.pdf', pages)
            assert events == 7 or f'programme {events:03}' in text
            geometry = json.loads((target / 'geometry.json').read_text())
            assert not geometry['errors'] and not geometry['requests'] and not any(page['overflow'] for page in geometry['pages'])
            max_difference = 0
            for index in range(1, pages + 1):
                filename = f'page-{index:02}.png'
                image = inspect_png(target / filename)
                if name == 'minimum':
                    diff = ImageChops.difference(image, inspect_png(first / filename))
                    assert max(ImageStat.Stat(diff).mean) <= .1
                    bands = [band.histogram() for band in diff.split()]
                    changed = max(sum(band[1:]) / (1080 * 1350) for band in bands)
                    assert changed <= .002
                    max_difference = max(max_difference, changed)
            for index in sorted({1, pages}):
                sample = target / f'page-{index:02}.png'
                (root / f'reference-{name}-{index:02}.png').write_bytes(sample.read_bytes())
            report['profiles'][name] = {'pages': pages, 'seconds': seconds, 'browser': geometry['browser'],
                'pdf_size': (target / 'magazine.pdf').stat().st_size, 'total_artifact_bytes': sum(f['size_bytes'] for f in manifest['files']),
                'cover_sha256': sha256((target / 'page-01.png').read_bytes()).hexdigest(), 'maximum_pixel_delta_fraction': max_difference}
        try:
            generate(work, 'over_ceiling', 501, teasers=30)
        except SnapshotConflict:
            assert not (work / 'over_ceiling').exists()
            report['over_roster_ceiling_rejected'] = True
        else:
            raise AssertionError('A 501-event archive was accepted')
    (root / 'visual.json').write_text(json.dumps(report, indent=2))


if __name__ == '__main__':
    qualify(Path(sys.argv[1]))
