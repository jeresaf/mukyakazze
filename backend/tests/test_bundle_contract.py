from hashlib import sha256
from io import BytesIO
import json
from uuid import UUID
from zipfile import ZipFile

import pytest
from editorial import bundle_contract as bundle
from editorial.snapshot_contract import SCHEMA_VERSION, SnapshotConflict, envelope

DATA = b'synthetic media bytes'
KEY = str(UUID(int=1))


def compiled(**changes):
    asset = {'id': KEY, 'size_bytes': len(DATA), 'mime_type': 'image/png',
             'sha256': sha256(DATA).hexdigest(), **changes}
    return envelope({'schema': SCHEMA_VERSION, 'purpose': 'INTERNAL_EDITORIAL_PREVIEW', 'media': [asset]})


def test_deterministic_archive_and_manifest():
    source = compiled()
    a, ah = bundle.build_bundle(source, lambda _: DATA)
    b, bh = bundle.build_bundle(source, lambda _: DATA)
    with a, b:
        content = a.read()
        assert content == b.read() and ah == bh == sha256(content).hexdigest()
    with ZipFile(BytesIO(content)) as z:
        assert z.namelist() == ['snapshot.json', 'manifest.json', 'media/'+KEY+'.png']
        assert json.loads(z.read('snapshot.json')) == source
        manifest = json.loads(z.read('manifest.json'))
        assert manifest['snapshot_sha256'] == source['sha256']
        assert z.read(manifest['assets'][0]['path']) == DATA
        assert z.testzip() is None


@pytest.mark.parametrize('change', [{'id':'../escape'}, {'size_bytes':0}, {'mime_type':'image/svg+xml'}, {'size_bytes':True}])
def test_invalid_manifest_rejected_before_byte_load(change):
    with pytest.raises(SnapshotConflict):
        bundle.build_bundle(compiled(**change), lambda _: pytest.fail('Unexpected asset read'))


@pytest.mark.parametrize('data', [b'wrong', b'x'*len(DATA), bytearray(DATA)])
def test_integrity_mismatch(data):
    with pytest.raises(SnapshotConflict):
        bundle.build_bundle(compiled(), lambda _: data)


def test_size_limit_before_loading(monkeypatch):
    monkeypatch.setattr(bundle, 'MAX_MEDIA_BYTES', len(DATA)-1)
    with pytest.raises(SnapshotConflict):
        bundle.build_bundle(compiled(), lambda _: pytest.fail('Unexpected asset read'))


def test_duplicate_asset_and_bad_snapshot_digest():
    doc = compiled()['snapshot']
    doc['media'].append(doc['media'][0])
    with pytest.raises(SnapshotConflict):
        bundle.build_bundle(envelope(doc), lambda _: pytest.fail('Unexpected asset read'))
    with pytest.raises(SnapshotConflict):
        bundle.build_bundle({**compiled(), 'sha256':'0'*64}, lambda _: DATA)
