"""Pure caption and opt-in real browser export checks (synthetic input only)."""
from copy import deepcopy
from hashlib import sha256
import os
from uuid import UUID

import pytest
from PIL import Image
from editorial.snapshot_contract import SnapshotConflict
from export_magazine import caption, export
from test_magazine_layout import fixture, packed


def test_caption_order_price_and_disclosures():
    doc, _ = fixture()
    doc['events'][1]['prices'] = [dict(tier='VIP',kind='PAID',amount_ugx=20000,note='Advance',ticket_url='https://example.test/private')]
    text = caption(doc).decode()
    assert text.startswith('INTERNAL EDITORIAL PREVIEW')
    assert text.index('1. Event 1') < text.index('7. Event 7')
    for label in ('Price unknown','UGX 20,000','CURATOR INVOLVED','PAID FEATURE','00:30 (next day)','unverified editorial teasers'):
        assert label in text
    assert 'https://example.test' not in text


def test_caption_flattens_editorial_newlines():
    doc, _ = fixture()
    doc['events'][0]['title']='Event\n1'
    assert '1. Event 1 |' in caption(doc).decode()


def test_reject_wrong_digest_before_export(tmp_path):
    raw, _ = packed(*fixture())
    source = tmp_path/'input.zip'; source.write_bytes(raw)
    with pytest.raises(SnapshotConflict): export(source,'0'*64,tmp_path/'result')
    assert not (tmp_path/'result').exists()


def test_no_overwrite_existing_directory(tmp_path):
    target=tmp_path/'result'; target.mkdir(); (target/'keep').write_text('keep')
    with pytest.raises(FileExistsError): export(tmp_path/'missing.zip','0'*64,target)
    assert (target/'keep').read_text()=='keep'


browser = pytest.mark.skipif(os.environ.get('MUK_RENDER_TEST')!='1',reason='Run in dedicated offline renderer qualification')


@browser
def test_export_real_png_pdf_and_manifest(tmp_path):
    raw,digest = packed(*fixture())
    source=tmp_path/'input.zip'; source.write_bytes(raw)
    target=tmp_path/'result'
    manifest=export(source,digest,target)
    assert manifest['page_count']==5 and manifest['bundle_sha256']==digest
    assert len(manifest['files'])==9
    assert {f['path'] for f in manifest['files']} | {'manifest.json'} == {p.name for p in target.iterdir()}
    for f in manifest['files']:
        data=(target/f['path']).read_bytes()
        assert len(data)==f['size_bytes'] and sha256(data).hexdigest()==f['sha256']
    assert (target/'magazine.pdf').read_bytes().startswith(b'%PDF-')
    with Image.open(target/'page-01.png') as im:
        assert im.size==(1080,1350)
    assert 'NOT FOR DISTRIBUTION' in (target/'caption.txt').read_text(encoding='utf-8')
    assert (target/'magazine.html').is_file()


@browser
def test_overflow_fails_closed_without_partial_output(tmp_path):
    doc,assets=fixture()
    doc['picks']['intro']='A long editorial introduction. '*1000
    raw,digest=packed(doc,assets)
    source=tmp_path/'input.zip'; source.write_bytes(raw)
    with pytest.raises(SnapshotConflict,match='Page-fit gate failed: page 2'):
        export(source,digest,tmp_path/'result')
    assert not (tmp_path/'result').exists()
    assert list(tmp_path.iterdir())==[source]


@browser
def test_week_continuation_with_unicode_titles_and_varied_listings(tmp_path):
    doc, assets = fixture()
    for index in range(7, 11):
        event = deepcopy(doc['events'][0])
        event.update(occurrence_id=str(UUID(int=600 + index)), rank=None, curator_playing=False, paid_feature=False)
        doc['events'].append(event)
    for index, event in enumerate(doc['events']):
        event.update(title=f'06G Café Noël — program {index + 1:02}',
                     venue={'name': '06G Assembly Hall', 'area': '06G Market'})
        event['category']['name'] = ['Music', 'Food & Nightlife', 'Culture & Arts'][index % 3]
        if index % 2:
            event['description'] = ''
    raw, digest = packed(doc, assets)
    source = tmp_path / 'week.zip'
    source.write_bytes(raw)
    target = tmp_path / 'edition'
    manifest = export(source, digest, target, publication_candidate=True)
    assert manifest['page_count'] == 6
    assert 'program 11' in (target / 'magazine.html').read_text(encoding='utf-8')
