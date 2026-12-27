"""Independent public magazine decisions and the singleton delivery stream."""
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import connection, transaction

from accounts.models import AuditEvent
from catalog.directory import directory_lock
from editorial.custody import custody_lock
from editorial.models import ArtifactVersion
from editorial.readiness import CONTRIBUTIONS

from .magazine_source import binding, require_rights, stage, verified_cover, verified_pdf
from .models import MagazineDecision, MagazineOutbox, MagazineRevision, MagazineStream, MagazineSubject, Stream
from .service import check_freshness, has, locked_authority, state
from .source import Conflict, lock_sources
from .wire import MAX_SEQUENCE, digest, magazine_environment

PREPARE = 'publishing.prepare_public_magazine'
AUTHORIZE = 'publishing.authorize_public_magazine'
RELEASE = 'publishing.release_public_magazine'
EMERGENCY = 'publishing.suspend_public_magazine'
PERMISSIONS = {'prepare': PREPARE, 'approve': AUTHORIZE, 'reject': AUTHORIZE, 'release': RELEASE,
               'withdraw': RELEASE, 'suspend': EMERGENCY, 'resume': EMERGENCY}
SOURCE_TABLES = ('editorial_issue', 'editorial_issueevent', 'editorial_comingup',
                 'editorial_renderjob', 'editorial_renderartifact', 'editorial_artifactversion',
                 'catalog_sponsor')


def lock_stream():
    if not settings.PUBLIC_MAGAZINE:
        raise Conflict('Operational magazine publication is disabled.')
    custody_lock()
    directory_lock()
    lock_sources()
    with connection.cursor() as cursor:
        cursor.execute('LOCK TABLE ' + ', '.join(SOURCE_TABLES) + ' IN SHARE MODE NOWAIT')
    stream = MagazineStream.objects.select_for_update().get(pk=1)
    environment = magazine_environment()
    if not stream.environment:
        stream.environment = environment
        stream.save(update_fields=['environment'])
    elif stream.environment != environment:
        raise Conflict('Magazine source environment does not match its stream.')
    return stream


def append(stream, operation):
    if stream.sequence >= MAX_SEQUENCE:
        raise Conflict('Magazine sequence exhausted.')
    entry = {'sequence': stream.sequence + 1, 'previous': stream.digest, 'operation': operation}
    checksum = digest(entry)
    MagazineOutbox.objects.create(sequence=entry['sequence'], digest=checksum, entry=entry)
    stream.sequence, stream.digest = entry['sequence'], checksum
    stream.save(update_fields=['sequence', 'digest'])


def independent(revision, actor):
    job = revision.custody.job
    if (actor.pk in {revision.preparer_id, job.requested_by_id, job.decision.actor_id, job.issue.created_by_id}
            or AuditEvent.objects.filter(actor=actor, target_id=job.issue_id, action__in=CONTRIBUTIONS).exists()):
        raise PermissionDenied('Public magazine authorization requires an independent account.')


def validate(revision):
    require_rights(revision, revision.custody)
    _, current = binding(revision.custody)
    if current != revision.source_binding or digest(revision.snapshot) != revision.snapshot_digest:
        raise Conflict('Magazine source or public inventory changed.')
    verified_cover(revision.snapshot)
    if revision.snapshot['detail'].get('download'):
        verified_pdf(revision.snapshot)


def authorization(revision, epoch):
    approval = revision.decisions.filter(action='approve').select_related('actor').last()
    if (not approval or approval.permission_epoch != epoch or
            approval.generation != approval.actor.session_version or not has(approval.actor, AUTHORIZE)):
        raise Conflict('Independent magazine authorization has expired.')
    independent(revision, approval.actor)
    return approval


def withdraw(stream, revision):
    if stream.active_id != revision.pk:
        raise Conflict('The selected magazine revision is no longer active.')
    append(stream, {'kind': 'withdraw', 'ordinal': stream.active_ordinal, 'revision': str(revision.pk)})
    stream.active = None
    stream.save(update_fields=['active'])


def reconcile(stream, epoch):
    if not stream.active_id:
        return
    revision = stream.active
    try:
        authorization(revision, epoch)
        validate(revision)
    except (Conflict, PermissionDenied, FileNotFoundError):
        MagazineDecision.objects.create(request_id=uuid4(), revision=revision, action='invalidate',
                                        reason='Magazine authorization or source evidence changed.',
                                        command_digest=digest(None))
        withdraw(stream, revision)


@transaction.atomic
def command(request, issue_id, values):
    stream = lock_stream()
    epoch = Stream.objects.values_list('permission_epoch', flat=True).get(pk=1)
    action = values['action']
    actor, expires_at = locked_authority(request, PERMISSIONS[action])
    identity = {key: str(value) if key in {'request_id', 'custody', 'revision', 'rights_until'} else value
                for key, value in values.items()}
    checksum = digest({'issue': str(issue_id), 'command': identity})
    previous = MagazineDecision.objects.filter(request_id=values['request_id']).first()
    if previous:
        if previous.actor_id != actor.pk or previous.command_digest != checksum:
            raise Conflict('This operation ID is already in use.')
        return previous

    revision = None
    if action in {'suspend', 'resume'}:
        suspended = action == 'suspend'
        if stream.suspended == suspended:
            raise Conflict('The requested emergency state is already in effect.')
        if not suspended:
            reconcile(stream, epoch)
        revision = stream.active
        append(stream, {'kind': 'suspend', 'suspended': suspended})
        stream.suspended = suspended
        stream.save(update_fields=['suspended'])
    elif action == 'prepare':
        custody = ArtifactVersion.objects.filter(pk=values['custody'], job__issue_id=issue_id).first()
        if not custody:
            raise Conflict('Select a render belonging to this issue.')
        document, source = binding(custody)
        subject, _ = MagazineSubject.objects.get_or_create(issue_id=issue_id)
        identifier = uuid4()
        # Check deadlines before creating the derivative.
        revision = MagazineRevision(id=identifier, subject=subject, predecessor=stream.active,
                                    custody=custody, preparer=actor, source_binding=source,
                                    review=values['review'], rights_until=values['rights_until'])
        require_rights(revision, custody)
        revision.snapshot = stage(subject, identifier, custody, document, include_pdf=values.get('include_pdf', False))
        revision.snapshot_digest = digest(revision.snapshot)
        revision.save(force_insert=True)
    else:
        revision = MagazineRevision.objects.filter(pk=values['revision'], subject__issue_id=issue_id).first()
        if not revision:
            raise Conflict('Select a revision belonging to this issue.')
        prior = state(revision)
        if action in {'approve', 'reject'}:
            independent(revision, actor)
            if prior != 'prepare' or values['snapshot_digest'] != revision.snapshot_digest:
                raise Conflict('The exact reviewed candidate is required.')
            if action == 'approve':
                pdf = revision.snapshot['detail'].get('download')
                if (pdf and values.get('pdf_sha256') != pdf['sha256']) or (not pdf and 'pdf_sha256' in values):
                    raise Conflict('Confirm the exact public PDF SHA-256 for approval.')
                validate(revision)
        elif action == 'release':
            approval = authorization(revision, epoch)
            if (prior != 'approve' or stream.suspended or stream.active_id != revision.predecessor_id
                    or actor.pk == approval.actor_id):
                raise Conflict('Release requires a current independently approved candidate and a separate operator.')
            validate(revision)
            if stream.active_id:
                MagazineDecision.objects.create(request_id=uuid4(), revision=stream.active, action='supersede',
                                                actor=actor, generation=actor.session_version,
                                                reason=values['reason'], command_digest=checksum)
            ordinal = stream.sequence + 1
            append(stream, {'kind': 'release', 'ordinal': ordinal, 'edition': revision.snapshot})
            stream.active = revision
            stream.active_ordinal = ordinal
            stream.save(update_fields=['active', 'active_ordinal'])
        else:
            withdraw(stream, revision)
    decision = MagazineDecision.objects.create(
        request_id=values['request_id'], revision=revision, actor=actor, generation=actor.session_version,
        permission_epoch=epoch, action=action, reason=values['reason'], command_digest=checksum,
    )
    check_freshness(request, expires_at)
    return decision
