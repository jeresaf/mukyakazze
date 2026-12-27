from uuid import uuid4

from django.conf import settings
from django.contrib.auth import BACKEND_SESSION_KEY, HASH_SESSION_KEY, SESSION_KEY, get_user_model
from django.contrib.sessions.models import Session
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from django.utils.crypto import constant_time_compare

from accounts.strong_auth import step_up_valid
from events.api import is_contributor
from .models import Decision, Dependency, Outbox, Revision, Stream, Subject
from .source import Conflict, lock_sources, record, staged_bytes, verify_image
from .wire import MAX_SEQUENCE, digest

PREPARE = 'publishing.prepare_event'
AUTHORIZE = 'publishing.authorize_event'
RELEASE = 'publishing.release_event'
PERMISSIONS = {'prepare': PREPARE, 'submit': PREPARE, 'approve': AUTHORIZE, 'reject': AUTHORIZE,
               'release': RELEASE, 'withdraw': RELEASE}
User = get_user_model()


def has(user, permission):
    return user.is_active and not user.is_superuser and user.has_perm(permission)


def state(revision):
    return revision.decisions.values_list('action', flat=True).last()


def append(stream, operation):
    if stream.sequence >= MAX_SEQUENCE:
        raise Conflict('Publication sequence exhausted.')
    entry = {'sequence': stream.sequence + 1, 'previous': stream.digest, 'operation': operation}
    checksum = digest(entry)
    Outbox.objects.create(sequence=entry['sequence'], digest=checksum, entry=entry)
    stream.sequence, stream.digest = entry['sequence'], checksum
    stream.save(update_fields=['sequence', 'digest'])


def public_id(subject):
    return 'event-' + subject.pk.hex


def deactivate(stream, subject, revision):
    subject.active = None
    subject.save(update_fields=['active'])
    append(stream, {'kind': 'withdraw', 'id': public_id(subject), 'revision': revision.number})


def approved(stream, revision):
    approval = revision.decisions.filter(action='approve').select_related('actor').last()
    return (approval if approval and approval.permission_epoch == stream.permission_epoch and approval.actor
            and approval.actor.session_version == approval.generation and has(approval.actor, AUTHORIZE) else None)


def reconcile(stream):
    if stream.source_epoch == stream.reconciled_epoch:
        return
    for subject in Subject.objects.filter(active__isnull=False).select_related('active').order_by('pk'):
        revision = subject.active
        try:
            _, _, _, current, _, _ = record(subject.occurrence_id)
        except Conflict:
            current = None
        if current != revision.source_digest or not approved(stream, revision):
            Decision.objects.create(request_id=uuid4(), revision=revision, action='invalidate',
                                    reason='Publication source or authorizer changed.', command_digest=digest(None))
            deactivate(stream, subject, revision)
    stream.reconciled_epoch = stream.source_epoch
    stream.save(update_fields=['reconciled_epoch'])


def current_actor(request, permission):
    return locked_authority(request, permission)[0]


def check_freshness(request, expires_at):
    # The row lock protects persisted state but cannot stop either clock.
    if expires_at <= timezone.now() or not step_up_valid(request):
        raise PermissionDenied('Current publication permission and fresh multi-factor verification are required.')


def locked_authority(request, permission):
    actor = User.objects.get(pk=request.user.pk)
    session = Session.objects.select_for_update().filter(
        session_key=request.session.session_key, expire_date__gt=timezone.now(),
    ).first()
    if not has(actor, permission) or actor.session_version != request.user.session_version or not session:
        raise PermissionDenied('Current publication permission and fresh multi-factor verification are required.')
    # The SQL cutoff was captured before waiting for the session lock.
    check_freshness(request, session.expire_date)
    # Authentication may have cached the session before the publication lock.
    # Recheck the locked MFA state, including types (1 == True == 1.0).
    persisted = session.get_decoded()
    auth_hash = persisted.get(HASH_SESSION_KEY)
    backend = persisted.get(BACKEND_SESSION_KEY)
    if (persisted.get(SESSION_KEY) != str(actor.pk)
            or backend not in settings.AUTHENTICATION_BACKENDS
            or backend != request.session.get(BACKEND_SESSION_KEY)
            or not isinstance(auth_hash, str)
            or not constant_time_compare(auth_hash, actor.get_session_auth_hash())
            or persisted.get('security_level') != 'mfa'
            or type(persisted.get('account_version')) is not int
            or persisted.get('account_version') != actor.session_version
            or type(persisted.get('security_step_up')) is not int
            or persisted.get('security_step_up') != request.session.get('security_step_up')):
        raise PermissionDenied('Publication session changed.')
    return actor, session.expire_date


def independent(actor, row, verification, revision):
    if actor.pk in (verification.actor_id, revision.preparer_id) or is_contributor(actor, row):
        raise PermissionDenied('Publication requires an independent actor.')


@transaction.atomic
def command(request, occurrence_id, values):
    lock_sources()
    stream = Stream.objects.select_for_update().get(pk=1)
    action = values['action']
    actor, expires_at = locked_authority(request, PERMISSIONS[action])
    request_id = values['request_id']
    binding = digest({'occurrence': str(occurrence_id), 'command': {
        name: str(value) if name in ('request_id', 'revision') else value for name, value in values.items()
    }})
    prior = Decision.objects.filter(request_id=request_id).select_related('revision__subject').first()
    if prior:
        if prior.actor_id != actor.pk or prior.command_digest != binding:
            raise Conflict('Request ID is already bound to a different command.')
        return prior.revision

    reconcile(stream)
    if action == 'withdraw':
        revision = Revision.objects.filter(pk=values.get('revision'), subject__occurrence_id=occurrence_id).select_related('subject').first()
        if not revision or revision.subject.active_id != revision.pk:
            raise Conflict('Only the active revision can be withdrawn.')
        deactivate(stream, revision.subject, revision)
    else:
        row, verification, snapshot, source_digest, dependencies, source_binding = record(occurrence_id)
        if action == 'prepare':
            if values.get('source_digest') != source_digest or not values.get('review'):
                raise Conflict('Refresh the public preview and confirm rights and privacy.')
            subject, _ = Subject.objects.get_or_create(occurrence=row)
            latest = subject.revisions.order_by('-number').first()
            if latest and latest.source_digest == source_digest and latest.predecessor_id == subject.active_id:
                latest_state = state(latest)
                if latest_state in ('prepare', 'submit') or (latest_state == 'approve' and approved(stream, latest)):
                    raise Conflict('A candidate for this source is already awaiting a decision.')
            number = (subject.revisions.aggregate(Max('number'))['number__max'] or 0) + 1
            identity = public_id(subject)
            snapshot['event'].update(id=identity, slug=identity)
            image = None
            if values.get('image'):
                if not row.poster_id:
                    raise Conflict('No reviewed source poster is available.')
                image = verify_image(row.poster)
                snapshot['event']['asset'] = {**{k: image[k] for k in ('width', 'height', 'type', 'alt')},
                                              'src': f"/api/public/v1/assets/{identity}/{number}/{image['sha256']}"}
            snapshot['image'] = {'version': 1, 'sha256': image['sha256'], 'bytes': image['bytes']} if image else None
            revision = Revision.objects.create(
                subject=subject, number=number, predecessor_id=subject.active_id, preparer=actor,
                source_digest=source_digest, source_binding=source_binding, snapshot=snapshot, review=values['review'],
            )
            Dependency.objects.bulk_create([Dependency(revision=revision, kind=kind, source_id=source_id)
                                            for kind, source_id in dependencies])
        else:
            revision = Revision.objects.filter(pk=values.get('revision'), subject__occurrence_id=occurrence_id).select_related('subject').first()
            if not revision or revision.source_digest != source_digest:
                raise Conflict('The publication source changed; prepare a new revision.')
            subject = revision.subject
            if subject.revisions.order_by('-number').values_list('id', flat=True).first() != revision.pk:
                raise Conflict('A newer publication candidate exists.')
            if action == 'submit':
                if revision.preparer_id != actor.pk or state(revision) != 'prepare':
                    raise Conflict('A prepared candidate must be submitted by its preparer.')
            elif action in ('approve', 'reject'):
                if state(revision) != 'submit':
                    raise Conflict('Only submitted candidates can be reviewed.')
                independent(actor, row, verification, revision)
            elif action == 'release':
                approval = approved(stream, revision)
                if state(revision) != 'approve' or not approval or actor.pk == approval.actor_id:
                    raise Conflict('A current independent approval and a different release actor are required.')
                independent(actor, row, verification, revision)
                if subject.active_id != revision.predecessor_id:
                    raise Conflict('The active revision changed.')
                if not subject.active_id and Subject.objects.filter(active__isnull=False).count() >= 1000:
                    raise Conflict('Disposable projection capacity reached.')
                if revision.snapshot['image']:
                    staged_bytes(revision.snapshot['image'])
                if subject.active_id:
                    Decision.objects.create(request_id=uuid4(), revision=subject.active, actor=actor,
                                            generation=actor.session_version, action='supersede',
                                            reason=values['reason'], command_digest=digest(None))
                subject.active = revision
                subject.save(update_fields=['active'])
                append(stream, {'kind': 'release', 'revision': revision.number, 'snapshot': revision.snapshot})
    Decision.objects.create(request_id=request_id, revision=revision, actor=actor, generation=actor.session_version,
                            permission_epoch=stream.permission_epoch, action=action,
                            reason=values['reason'], command_digest=binding)
    check_freshness(request, expires_at)
    return revision
