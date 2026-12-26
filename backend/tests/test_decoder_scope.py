"""Synthetic decoder boundary checks without a database or renderer."""
import json
from hashlib import sha256
from io import BytesIO
from types import SimpleNamespace

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image, UnidentifiedImageError
from rest_framework.exceptions import ValidationError

from catalog.media import clean_image
from editorial.layout import read_bundle
from editorial.snapshot_contract import SnapshotConflict
from export_magazine import check_outputs
from publishing import source
from test_magazine_layout import fixture, packed


def picture(fmt):
    stream = BytesIO()
    Image.new('RGB', (20, 20), 'blue').save(stream, format=fmt)
    return stream.getvalue()


@pytest.mark.parametrize('fmt', ['JPEG', 'PNG'])
def test_supported_images_survive_upload_and_publication(fmt, tmp_path, monkeypatch):
    monkeypatch.setattr(source, 'image_root', lambda: tmp_path)
    asset = clean_image(SimpleUploadedFile('photo', picture(fmt)))
    result = source.verify_image(SimpleNamespace(**asset, alt_text='Blue square'))
    assert result['type'] == 'image/png'
    assert result['width'] == result['height'] == 20


@pytest.mark.parametrize(('boundary', 'fmt'), [
    ('upload', 'GIF'), ('publication', 'GIF'), ('bundle', 'GIF'), ('export', 'GIF'),
    ('publication', 'JPEG'), ('bundle', 'JPEG'), ('export', 'JPEG'),
])
def test_disallowed_decoder_never_runs(boundary, fmt, monkeypatch, tmp_path):
    data = picture(fmt)
    factory, accepts = Image.OPEN[fmt]
    calls = []

    def observe(*args, **kwargs):
        calls.append(True)
        return factory(*args, **kwargs)

    monkeypatch.setitem(Image.OPEN, fmt, (observe, accepts))
    metadata = dict(size_bytes=len(data), sha256=sha256(data).hexdigest())
    if boundary == 'upload':
        with pytest.raises(ValidationError):
            clean_image(SimpleUploadedFile('image.png', data, content_type='image/png'))
    elif boundary == 'publication':
        with pytest.raises(source.Conflict):
            source.verify_image(SimpleNamespace(content=data, mime_type='image/png', **metadata))
    elif boundary == 'bundle':
        doc, assets = fixture()
        item = doc['media'][0]
        item.update(metadata)
        assets[item['id']] = data
        raw, digest = packed(doc, assets)
        with pytest.raises(SnapshotConflict):
            read_bundle(BytesIO(raw), digest)
    else:
        pages = [dict(page=i, width=1080, height=1350, scrollWidth=1080, scrollHeight=1350,
                      overflow=False) for i in range(1, 6)]
        (tmp_path / 'geometry.json').write_text(json.dumps(dict(pages=pages, requests=0, errors=0)))
        (tmp_path / 'page-01.png').write_bytes(data)
        with pytest.raises((SnapshotConflict, UnidentifiedImageError)):
            check_outputs(tmp_path)
    assert not calls
