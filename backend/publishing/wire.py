"""Operational wire subset: ASCII property names and safe JSON integer values."""
import hashlib
import hmac
import json
import os
import re
from pathlib import Path

STREAM = 'operational-events'
GENESIS = '0' * 64
LEASE_MS = 30_000
MAX_SEQUENCE = 2**53 - 1
IMAGE_LIMIT = 2 * 1024 * 1024


def environment():
    value = os.environ.get('MUK_EVENT_PUBLICATION_ENV', '')
    if not re.fullmatch(r'phase09b-[a-z0-9-]{1,48}', value):
        raise ValueError('Invalid disposable publication environment')
    return value


def magazine_environment():
    value = os.environ.get('MUK_PUBLIC_MAGAZINE_ENV', '')
    if not re.fullmatch(r'phase09c-[a-z0-9-]{1,48}', value):
        raise ValueError('Invalid disposable magazine environment')
    return value


def canonical(value):
    if value is None or isinstance(value, (bool, str)):
        pass
    elif type(value) is int and -MAX_SEQUENCE <= value <= MAX_SEQUENCE:
        pass
    elif isinstance(value, (list, tuple)):
        for item in value:
            canonical(item)
    elif isinstance(value, dict) and all(re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*', key) for key in value):
        for item in value.values():
            canonical(item)
    else:
        raise ValueError('Unsupported publication data')
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def image_root():
    value = Path(os.environ.get('MUK_EVENT_PUBLICATION_IMAGES', ''))
    if not value.is_absolute() or value.resolve(strict=True) != value or not value.is_dir():
        raise ValueError('Publication image directory unavailable')
    return value


def key_bytes(variable='MUK_EVENT_PUBLICATION_KEY'):
    path = Path(os.environ.get(variable, ''))
    if not path.is_absolute() or path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077:
        raise ValueError('Publication transport key unavailable')
    value = path.read_bytes()
    if len(value) != 32:
        raise ValueError('Invalid publication transport key')
    return value


def sign(key, domain, body):
    return hmac.new(key, domain.encode() + b'\0' + body, hashlib.sha256).hexdigest()
