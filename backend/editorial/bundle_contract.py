"""Deterministic internal magazine archive writer; no Django or filesystem paths from input."""
from hashlib import sha256
from tempfile import SpooledTemporaryFile
from uuid import UUID
from zipfile import ZipFile, ZipInfo, ZIP_STORED

from .snapshot_contract import SCHEMA_VERSION, SnapshotConflict, canonical_bytes, envelope

MAX_MEDIA_BYTES = 64 * 1024 * 1024
MAX_ASSETS = 512
MAX_ASSET_BYTES = 5 * 1024 * 1024
BUNDLE_SCHEMA = 'mukyakazze.magazine.bundle/1'


def member(archive, path, content):
    info = ZipInfo(path, date_time=(1980, 1, 1, 0, 0, 0))
    info.create_system = 3
    info.external_attr = 0o100600 << 16
    info.compress_type = ZIP_STORED
    archive.writestr(info, content)


def build_bundle(compiled, load_asset):
    """Return (seekable archive, digest). Caller owns the file and must close it.

    load_asset(descriptor) must supply bytes from the exact approved source.
    The archive is never returned until every asset and the snapshot are verified.
    """
    doc = compiled['snapshot']
    if (doc.get('schema') != SCHEMA_VERSION or doc.get('purpose') != 'INTERNAL_EDITORIAL_PREVIEW'
            or envelope(doc) != compiled):
        raise SnapshotConflict('Invalid compiled snapshot.')
    assets = doc['media']
    if len(assets) > MAX_ASSETS:
        raise SnapshotConflict('Too many assets for synchronous bundle export.')
    paths, seen, total = [], set(), 0
    for asset in assets:
        key = asset['id']
        try:
            valid_id = str(UUID(key)) == key
        except (ValueError, TypeError, AttributeError):
            valid_id = False
        size = asset['size_bytes']
        mime = asset['mime_type']
        if (not valid_id or key in seen or type(size) is not int or not 0 < size <= MAX_ASSET_BYTES
                or mime not in ('image/png', 'image/jpeg')):
            raise SnapshotConflict('Invalid asset manifest.')
        seen.add(key)
        total += size
        paths.append((asset, 'media/'+key+('.png' if mime == 'image/png' else '.jpg')))
    if total > MAX_MEDIA_BYTES:
        raise SnapshotConflict('Media exceeds synchronous bundle size limit.')
    paths.sort(key=lambda item: item[1])
    file = SpooledTemporaryFile(max_size=1024*1024, mode='w+b')
    try:
        with ZipFile(file, 'w', compression=ZIP_STORED, allowZip64=False) as archive:
            member(archive, 'snapshot.json', canonical_bytes(compiled))
            manifest = {'schema': BUNDLE_SCHEMA, 'purpose': doc['purpose'],
                        'snapshot_sha256': compiled['sha256'],
                        'assets': [{'path': path, 'id': asset['id'], 'sha256': asset['sha256'],
                                    'size_bytes': asset['size_bytes']} for asset, path in paths]}
            member(archive, 'manifest.json', canonical_bytes(manifest))
            for asset, path in paths:
                data = load_asset(asset)
                if (not isinstance(data, bytes) or len(data) != asset['size_bytes']
                        or sha256(data).hexdigest() != asset['sha256']):
                    raise SnapshotConflict('Approved media byte integrity mismatch.')
                member(archive, path, data)
        file.seek(0)
        digest = sha256()
        for block in iter(lambda: file.read(1024*1024), b''):
            digest.update(block)
        file.seek(0)
        return file, digest.hexdigest()
    except BaseException:
        file.close()
        raise
