"""Private POSIX artifact custody. No client-controlled filesystem paths."""
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
from struct import error as StructError
from tempfile import SpooledTemporaryFile

from django.conf import settings
from PIL import Image

CHUNK = 1024 * 1024
MAX_BUNDLE = 74 * CHUNK
MAX_OUTPUT = 256 * CHUNK
DIGEST = re.compile(r'[0-9a-f]{64}')
PAGE_NAME = re.compile(r'page-(?:0[1-9]|[1-5][0-9]|60)\.png')
INVENTORY = {'magazine.html', 'magazine.pdf', 'caption.txt', 'geometry.json'}


class RenderIntegrityError(ValueError):
    pass


def require(test, message):
    if not test:
        raise RenderIntegrityError(message)


def artifact_mime(name):
    if PAGE_NAME.fullmatch(name):
        return 'image/png'
    return {'magazine.pdf': 'application/pdf', 'caption.txt': 'text/plain'}.get(name)


def artifact_root():
    root = Path(settings.RENDER_ARTIFACT_ROOT)
    require(bool(settings.RENDER_ARTIFACT_ROOT) and root.is_absolute() and root.resolve() == root,
            'Configure an absolute, canonical artifact root.')
    return root


def attempt_path(job):
    return artifact_root() / job.pk.hex / job.attempt.hex


@contextmanager
def open_directory(root, *components):
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(root, flags)
    try:
        require(not os.fstat(fd).st_mode & 0o027, 'Artifact directories must be private.')
        for component in components:
            child = os.open(component, flags, dir_fd=fd)
            os.close(fd)
            fd = child
            require(not os.fstat(fd).st_mode & 0o027, 'Artifact directories must be private.')
        yield fd
    finally:
        os.close(fd)


@contextmanager
def open_regular(directory, name, limit):
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    try:
        file = os.fstat(fd)
        require(stat.S_ISREG(file.st_mode) and file.st_nlink == 1 and 0 < file.st_size <= limit,
                'Invalid render file size or type.')
        with os.fdopen(fd, 'rb', closefd=False) as source:
            yield source
    finally:
        os.close(fd)


def copy_digest(source, limit, destination=None):
    size = 0
    digest = sha256()
    for block in iter(lambda: source.read(CHUNK), b''):
        size += len(block)
        require(size <= limit, 'Render file exceeds size limit.')
        digest.update(block)
        if destination is not None:
            destination.write(block)
    require(size > 0, 'Empty render file.')
    return size, digest.hexdigest()


def verify_type(source, name):
    source.seek(0)
    if name == 'magazine.pdf':
        require(re.fullmatch(rb'%PDF-[12]\.[0-9]', source.read(8)), 'Invalid PDF signature.')
        source.seek(max(0, source.seek(0, os.SEEK_END) - 1024))
        require(source.read().rstrip().endswith(b'%%EOF'), 'Incomplete PDF.')
    elif PAGE_NAME.fullmatch(name):
        try:
            with Image.open(source, formats=['PNG']) as image:
                require(image.size == (1080, 1350) and not image.is_animated, 'Invalid PNG page.')
                image.verify()
        except (OSError, SyntaxError, EOFError, StructError, Image.DecompressionBombError) as exc:
            raise RenderIntegrityError('Invalid PNG page.') from exc
    elif name == 'magazine.html':
        require(source.read(15).lower() == b'<!doctype html>', 'Invalid HTML signature.')
    else:
        text = source.read(CHUNK + 1)
        require(len(text) <= CHUNK and b'\x00' not in text, 'Invalid textual output.')
        try:
            decoded = text.decode('utf-8')
            if name == 'geometry.json':
                require(isinstance(json.loads(decoded), (dict, list)), 'Invalid geometry report.')
        except (UnicodeError, ValueError, RecursionError) as exc:
            raise RenderIntegrityError('Invalid textual output.') from exc


def import_artifacts(job, output):
    """Verify every manifest entry; copy only downloadable files into custody."""
    root = artifact_root()
    with open_directory(root) as root_fd:
        try:
            os.mkdir(job.pk.hex, 0o750, dir_fd=root_fd)
            os.fsync(root_fd)
        except FileExistsError:
            pass
    with open_directory(root, job.pk.hex) as job_fd:
        os.mkdir(job.attempt.hex, 0o750, dir_fd=job_fd)
        os.fsync(job_fd)
    with open_directory(output) as output_fd, open_directory(root, job.pk.hex, job.attempt.hex) as target:
        with open_regular(output_fd, 'manifest.json', 128 * 1024) as source:
            raw = source.read(128 * 1024 + 1)
        require(len(raw) <= 128 * 1024, 'Export manifest exceeds size limit.')
        manifest = json.loads(raw)
        require(isinstance(manifest, dict), 'Invalid export manifest.')
        pages = manifest.get('page_count')
        require(manifest.get('schema') == 'mukyakazze.magazine.export/1'
                and manifest.get('purpose') == 'INTERNAL_EDITORIAL_PREVIEW'
                and manifest.get('bundle_sha256') == job.bundle_sha256
                and manifest.get('snapshot_sha256') == job.snapshot_sha256
                and type(pages) is int and 5 <= pages <= 60, 'Export manifest does not match the render job.')
        names = INVENTORY | {f'page-{i:02}.png' for i in range(1, pages + 1)}
        entries = manifest.get('files')
        require(isinstance(entries, list) and len(entries) == len(names)
                and all(isinstance(entry, dict) and isinstance(entry.get('path'), str) for entry in entries)
                and {entry['path'] for entry in entries} == names
                and set(os.listdir(output_fd)) == names | {'manifest.json'}, 'Invalid output inventory.')
        artifacts = []
        remaining = MAX_OUTPUT
        for entry in entries:
            name, size, digest = entry['path'], entry.get('size_bytes'), entry.get('sha256')
            require(type(size) is int and 0 < size <= remaining
                    and isinstance(digest, str) and DIGEST.fullmatch(digest), 'Invalid artifact metadata.')
            mime = artifact_mime(name)
            with open_regular(output_fd, name, size) as source:
                if mime:
                    fd = os.open(name, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o640, dir_fd=target)
                    with os.fdopen(fd, 'w+b') as copy:
                        actual = copy_digest(source, size, copy)
                        verify_type(copy, name)
                        os.fchmod(copy.fileno(), 0o440)
                        os.fsync(copy.fileno())
                    artifacts.append({'name': name, 'mime': mime, 'size': size, 'sha256': digest})
                else:
                    actual = copy_digest(source, size)
                    verify_type(source, name)
                require(actual == (size, digest), 'Artifact bytes did not match the manifest.')
            remaining -= size
        os.fsync(target)
    return sha256(raw).hexdigest(), pages, artifacts


def verified_download(job, artifact):
    require(artifact_mime(artifact.name) == artifact.mime and 0 < artifact.size <= MAX_OUTPUT,
            'Invalid stored artifact metadata.')
    copy = SpooledTemporaryFile(max_size=CHUNK, mode='w+b')
    try:
        with open_directory(artifact_root(), job.pk.hex, job.attempt.hex) as directory:
            with open_regular(directory, artifact.name, artifact.size) as source:
                require(copy_digest(source, artifact.size, copy) == (artifact.size, artifact.sha256),
                        'Stored artifact integrity mismatch.')
        copy.seek(0)
        return copy
    except BaseException:
        copy.close()
        raise
