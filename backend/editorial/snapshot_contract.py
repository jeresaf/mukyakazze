"""Canonical Phase 06A internal snapshot encoding, independent of Django."""
import hashlib
import json

SCHEMA_VERSION = 'mukyakazze.magazine.snapshot/1'
MAX_SNAPSHOT_BYTES = 8 * 1024 * 1024


class SnapshotConflict(ValueError):
    """Current approval or content cannot satisfy the requested compilation."""


def canonical_bytes(document):
    """UTF-8 JSON, sorted object keys, preserved array order, no nonfinite numbers."""
    return json.dumps(document, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False).encode('utf-8')


def envelope(document):
    payload = canonical_bytes(document)
    if len(payload) > MAX_SNAPSHOT_BYTES:
        raise SnapshotConflict('Snapshot exceeds the internal compilation size limit.')
    return {'snapshot': document, 'sha256': hashlib.sha256(payload).hexdigest()}
