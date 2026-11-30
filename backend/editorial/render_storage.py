"""Private POSIX artifact custody. No client-controlled filesystem paths."""
from contextlib import ExitStack, contextmanager
import errno
from hashlib import sha256
from itertools import islice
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
HEX_ID = re.compile(r'[0-9a-f]{32}')
PARTIAL = re.compile(r'\.([0-9a-f]{32})\.partial')
RESTORE_MARKER = '.restore-pending'
MAX_ATTEMPTS_SCAN = 4096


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


class PosixCustody:
    """Storage interface keyed only by server-generated job and attempt UUIDs."""

    def __init__(self, root=None):
        self.root = root if root is not None else artifact_root()

    def assert_ready(self):
        with open_directory(self.root) as root:
            require(not exists(root, RESTORE_MARKER), 'Custody is awaiting restore verification.')

    @contextmanager
    def open_version(self, job, attempt, *, exclusive=False):
        import fcntl

        with open_directory(self.root, job.hex, attempt.hex) as directory:
            mode = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
            fcntl.flock(directory, mode | fcntl.LOCK_NB)
            yield CustodyFiles(directory)

    @contextmanager
    def stage_version(self, job, attempt, *, restoring=False):
        if not restoring:
            self.assert_ready()
        pending = f'.{attempt.hex}.partial'
        with open_directory(self.root) as root:
            try:
                os.mkdir(job.hex, 0o750, dir_fd=root)
                os.fsync(root)
            except FileExistsError:
                pass
        with open_directory(self.root, job.hex) as parent:
            require(not exists(parent, attempt.hex), 'Custody version already exists.')
            os.mkdir(pending, 0o750, dir_fd=parent)
            os.fsync(parent)
            with open_directory(self.root, job.hex, pending) as target:
                yield CustodyFiles(target)
                os.fsync(target)
            require(not exists(parent, attempt.hex), 'Custody version already exists.')
            os.rename(pending, attempt.hex, src_dir_fd=parent, dst_dir_fd=parent)
            os.fsync(parent)

    def remove(self, job, attempt, *, partial=False):
        import fcntl

        leaf = f'.{attempt.hex}.partial' if partial else attempt.hex
        with ExitStack() as directories:
            try:
                parent = directories.enter_context(open_directory(self.root, job.hex))
                directory = directories.enter_context(open_directory(self.root, job.hex, leaf))
            except FileNotFoundError:
                if not self.root.is_dir():
                    raise
            else:
                fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
                names = bounded_names(directory, 62)
                for name in names:
                    require(artifact_mime(name) is not None, 'Unexpected custody member.')
                    inode = os.stat(name, dir_fd=directory, follow_symlinks=False)
                    require(stat.S_ISREG(inode.st_mode) and inode.st_nlink == 1, 'Unsafe custody member.')
                for name in names:
                    os.unlink(name, dir_fd=directory)
                os.fsync(directory)
                os.rmdir(leaf, dir_fd=parent)
                os.fsync(parent)
        with open_directory(self.root) as root:
            try:
                os.rmdir(job.hex, dir_fd=root)
                os.fsync(root)
            except OSError as exc:
                if exc.errno not in (errno.ENOENT, errno.ENOTEMPTY):
                    raise

    def inventory(self, *, restoring=False):
        """Bounded physical usage, including interrupted writes and orphans."""
        if not restoring:
            self.assert_ready()
        entries = []
        with open_directory(self.root) as root:
            space = os.fstatvfs(root)
            for job in bounded_names(root, MAX_ATTEMPTS_SCAN + 1):
                if job == RESTORE_MARKER and restoring:
                    continue
                require(HEX_ID.fullmatch(job), 'Unexpected custody directory.')
                with open_directory(self.root, job) as parent:
                    for leaf in bounded_names(parent, MAX_ATTEMPTS_SCAN):
                        partial = PARTIAL.fullmatch(leaf)
                        require((partial or HEX_ID.fullmatch(leaf)) and len(entries) < MAX_ATTEMPTS_SCAN,
                                'Custody inventory exceeds bounds or contains an unexpected entry.')
                        with open_directory(self.root, job, leaf) as directory:
                            size = 0
                            for name in bounded_names(directory, 62):
                                file = os.stat(name, dir_fd=directory, follow_symlinks=False)
                                require(artifact_mime(name) and stat.S_ISREG(file.st_mode) and file.st_nlink == 1,
                                        'Unexpected custody member.')
                                size += file.st_size
                        entries.append((job, partial[1] if partial else leaf, bool(partial), size))
        return entries, space.f_bavail * space.f_frsize

    def ensure_capacity(self, size):
        entries, free = self.inventory()
        require(sum(row[3] for row in entries) + size <= settings.CUSTODY_CAPACITY_BYTES and size + CHUNK <= free,
                'Custody capacity is exhausted.')


class CustodyFiles:
    def __init__(self, directory):
        self.directory = directory

    def names(self):
        return bounded_names(self.directory, 62)

    def read(self, name, size):
        require(artifact_mime(name), 'Invalid custody filename.')
        return open_regular(self.directory, name, size)

    @contextmanager
    def write(self, name):
        require(artifact_mime(name), 'Invalid custody filename.')
        fd = os.open(name, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o640, dir_fd=self.directory)
        with os.fdopen(fd, 'w+b') as output:
            yield output
            output.flush()
            os.fchmod(output.fileno(), 0o440)
            os.fsync(output.fileno())


def bounded_names(directory, limit):
    with os.scandir(directory) as listing:
        names = [entry.name for entry in islice(listing, limit + 1)]
    require(len(names) <= limit, 'Custody inventory exceeds bounds.')
    return sorted(names)


def exists(directory, name):
    try:
        os.stat(name, dir_fd=directory, follow_symlinks=False)
        return True
    except FileNotFoundError:
        return False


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
    storage = PosixCustody()
    with open_directory(output) as output_fd:
        with open_regular(output_fd, 'manifest.json', 128 * 1024) as source:
            raw = source.read(128 * 1024 + 1)
        require(len(raw) <= 128 * 1024, 'Export manifest exceeds size limit.')
        manifest = json.loads(raw)
        require(isinstance(manifest, dict), 'Invalid export manifest.')
        pages = manifest.get('page_count')
        purpose = 'CONTROLLED_PUBLICATION_CANDIDATE' if job.purpose == 'PUBLICATION' else 'INTERNAL_EDITORIAL_PREVIEW'
        require(manifest.get('schema') == 'mukyakazze.magazine.export/1'
                and manifest.get('purpose') == purpose
                and manifest.get('bundle_sha256') == job.bundle_sha256
                and manifest.get('snapshot_sha256') == job.snapshot_sha256
                and type(pages) is int and 5 <= pages <= 60, 'Export manifest does not match the render job.')
        names = INVENTORY | {f'page-{i:02}.png' for i in range(1, pages + 1)}
        entries = manifest.get('files')
        require(isinstance(entries, list) and len(entries) == len(names)
                and all(isinstance(entry, dict) and isinstance(entry.get('path'), str) for entry in entries)
                and {entry['path'] for entry in entries} == names
                and set(bounded_names(output_fd, 65)) == names | {'manifest.json'}, 'Invalid output inventory.')
        sizes = [entry.get('size_bytes') for entry in entries]
        require(all(type(size) is int and size > 0 for size in sizes) and sum(sizes) <= MAX_OUTPUT,
                'Invalid total output size.')
        storage.ensure_capacity(sum(entry['size_bytes'] for entry in entries if artifact_mime(entry['path'])))
        with storage.stage_version(job.pk, job.attempt) as target:
            artifacts = copy_exports(output_fd, target, entries)
    return sha256(raw).hexdigest(), pages, artifacts


def copy_exports(output_fd, target, entries):
    artifacts = []
    for entry in entries:
        name, size, digest = entry['path'], entry['size_bytes'], entry.get('sha256')
        require(isinstance(digest, str) and DIGEST.fullmatch(digest), 'Invalid artifact metadata.')
        mime = artifact_mime(name)
        with open_regular(output_fd, name, size) as source:
            if mime:
                with target.write(name) as copy:
                    actual = copy_digest(source, size, copy)
                    verify_type(copy, name)
                artifacts.append({'name': name, 'mime': mime, 'size': size, 'sha256': digest})
            else:
                actual = copy_digest(source, size)
                verify_type(source, name)
            require(actual == (size, digest), 'Artifact bytes did not match the manifest.')
    return artifacts


def verified_download(version, artifact):
    require(artifact_mime(artifact.name) == artifact.mime and 0 < artifact.size <= MAX_OUTPUT,
            'Invalid stored artifact metadata.')
    copy = SpooledTemporaryFile(max_size=CHUNK, mode='w+b')
    try:
        with version.read(artifact.name, artifact.size) as source:
            require(copy_digest(source, artifact.size, copy) == (artifact.size, artifact.sha256),
                    'Stored artifact integrity mismatch.')
        copy.seek(0)
        return copy
    except BaseException:
        copy.close()
        raise
