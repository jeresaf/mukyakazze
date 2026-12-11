"""Map a verified Phase 06 publication render into a public-only candidate."""
from contextlib import closing
from datetime import timedelta
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import re
import stat
from uuid import UUID, uuid4

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.utils import timezone
from PIL import Image

from editorial.compilation import SnapshotConflict
from editorial.custody import downloadable, open_download, verify_version
from editorial.models import RenderJob
from editorial.publication import published_files
from editorial.render_jobs import check_revision
from editorial.render_storage import PosixCustody, RenderIntegrityError

from .filesystem import sync_directory
from .public_pdf import PDF_LIMIT, render_public_pdf
from .source import Conflict
from .wire import IMAGE_LIMIT, canonical

PRIVATE_TEXT = re.compile(r'https?://|www\.|[^\s]+@[^\s]+|(?:private|secret)[_-]canary', re.I)


def copy(value, limit):
    if not value or value != value.strip() or len(value.encode('utf-16-le')) // 2 > limit or PRIVATE_TEXT.search(value):
        raise Conflict('Selected editorial text needs public review.')
    return value


def binding(custody):
    job = custody.job
    if (job.state != RenderJob.State.SUCCEEDED or job.purpose != RenderJob.Purpose.PUBLICATION
            or not re.fullmatch(r'sha256:[0-9a-f]{64}', job.image_id)
            or not all(re.fullmatch(r'[0-9a-f]{64}', value) for value in (job.bundle_sha256, job.manifest_sha256))
            or not downloadable(custody)):
        raise Conflict('Select an available publication-purpose render.')
    storage = PosixCustody()
    storage.assert_ready()
    try:
        inventory = published_files(custody)
        document = check_revision(job)['snapshot']
        verify_version(storage, custody)
    except (RenderIntegrityError, SnapshotConflict, PermissionDenied) as error:
        raise Conflict('The editorial approval or verified custody is no longer current.') from error
    return document, {
        'attempt': str(custody.pk), 'issueVersion': job.issue_version, 'decision': str(job.decision_id),
        'snapshot': job.snapshot_sha256, 'manifest': custody.manifest_sha256, 'custodyRevision': custody.revision,
        'sourceCover': inventory['page-01.png']['sha256'],
    }


def derivative_root():
    root = Path(os.environ.get('MUK_PUBLIC_MAGAZINE_DERIVATIVES', ''))
    custody = Path(settings.RENDER_ARTIFACT_ROOT).resolve(strict=True)
    if (not root.is_absolute() or root.resolve(strict=True) != root or not root.is_dir()
            or root.is_relative_to(custody) or custody.is_relative_to(root)):
        raise Conflict('A separate public derivative directory is required.')
    return root


def derivative_path(snapshot, kind):
    detail = snapshot['detail']
    identifiers = (detail['id'], detail['revision'], detail[kind]['id'])
    if any(str(UUID(value)) != value for value in identifiers):
        raise Conflict('Invalid derivative identity.')
    return derivative_root() / '-'.join(identifiers)


def cover_path(snapshot):
    return derivative_path(snapshot, 'cover')


def cover_bytes(custody):
    artifact = custody.job.artifacts.get(name='page-01.png')
    with closing(open_download(custody.job, artifact)) as source, Image.open(source, formats=['PNG']) as original:
        if original.size != (1080, 1350) or getattr(original, 'n_frames', 1) != 1:
            raise Conflict('Unexpected rendered cover geometry.')
        image = Image.new('RGB', original.size)
        image.paste(original.convert('RGB'))
        image.thumbnail((640, 800), Image.Resampling.LANCZOS)
        output = BytesIO()
        image.save(output, format='PNG')
    data = output.getvalue()
    if len(data) > IMAGE_LIMIT:
        raise Conflict('Public cover exceeds its byte budget.')
    return data


def stage(subject, revision, custody, document, *, include_pdf=False):
    title = copy(document['cover']['name'], 160)
    summary = copy(document['cover']['subtitle'], 600)
    sections = [
        {'heading': copy(line['title'], 160), 'blocks': [{'kind': 'paragraph', 'text': copy(line['body'], 2500)}]}
        for line in document['cover']['lines']
    ]
    if not 1 <= len(sections) <= 12:
        raise Conflict('Select an edition with reviewed cover reading sections.')
    data = cover_bytes(custody)
    descriptor = {'id': str(uuid4()), 'sha256': sha256(data).hexdigest(), 'type': 'image/png',
                  'bytes': len(data), 'width': 640, 'height': 800, 'alt': title}
    identifiers = {'version': 1, 'id': str(subject.pk), 'revision': str(revision), 'language': 'en'}
    snapshot = {
        'detail': {**identifiers, 'slug': f"weekly-{subject.pk.hex}", 'title': title,
                   'date': document['issue']['week_start'], 'summary': summary,
                   'cover': descriptor, 'download': None, 'events': []},
        'reading': {**identifiers, 'sections': sections},
    }
    if include_pdf:
        if not settings.PUBLIC_MAGAZINE_PDF:
            raise Conflict('Public PDF preparation is disabled.')
        pdf = render_public_pdf(snapshot)
        snapshot['detail']['download'] = {'id': str(uuid4()), 'sha256': sha256(pdf).hexdigest(),
                                          'bytes': len(pdf), 'type': 'application/pdf'}
    if len(canonical(snapshot)) > 4000:
        raise Conflict('Public reading exceeds its encoded byte budget.')
    write_derivative(snapshot, 'cover', data)
    if include_pdf:
        write_derivative(snapshot, 'download', pdf)
    sync_directory(derivative_root())
    return snapshot


def write_derivative(snapshot, kind, data):
    fd = os.open(derivative_path(snapshot, kind), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o440 if kind == 'download' else 0o640)
    with os.fdopen(fd, 'wb') as target:
        target.write(data)
        target.flush()
        os.fsync(target.fileno())

def verified_cover(snapshot):
    return verified_derivative(snapshot, 'cover', IMAGE_LIMIT)


def verified_pdf(snapshot):
    if not settings.PUBLIC_MAGAZINE_PDF or not snapshot['detail'].get('download'):
        raise Conflict('Public PDF is unavailable.')
    data = verified_derivative(snapshot, 'download', PDF_LIMIT)
    if data != render_public_pdf(snapshot):
        raise Conflict('Public PDF does not match the reviewed reading.')
    return data


def verified_derivative(snapshot, kind, limit):
    asset = snapshot['detail'][kind]
    if not 0 < asset['bytes'] <= limit:
        raise Conflict('Invalid public derivative size.')
    fd = os.open(derivative_path(snapshot, kind), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as source:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size != asset['bytes']:
            raise Conflict('Public derivative is unavailable.')
        data = source.read(asset['bytes'] + 1)
    if len(data) != asset['bytes'] or sha256(data).hexdigest() != asset['sha256']:
        raise Conflict('Public derivative integrity changed.')
    return data


def require_rights(revision, custody):
    now = timezone.now()
    # A signed lease must expire before either known deadline.
    horizon = now + timedelta(seconds=32)
    if revision.rights_until <= horizon or not downloadable(custody, horizon):
        raise Conflict('Publication rights or custody expire before the next lease ends.')
