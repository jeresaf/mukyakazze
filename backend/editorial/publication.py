"""Controlled magazine publication. All authority changes are transactional."""
from datetime import timedelta
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import connection, transaction
from django.db.models import Count, Q
from django.utils import timezone

from accounts.models import AuditEvent, User
from accounts.services import audit
from .custody import custody_lock, downloadable, expected_inventory, verify_version
from .models import (ArtifactReference, ArtifactVersion, DistributionEvent, MagazinePublication,
                     PublicationDecision, PublicationRecipient, PublicationVersion, RenderJob)
from .readiness import CONTRIBUTIONS
from .render_jobs import check_revision
from .render_storage import PAGE_NAME, PosixCustody, require

PREPARE = 'editorial.prepare_magazine'
AUTHORIZE = 'editorial.authorize_magazine'
RELEASE = 'editorial.release_magazine'
DISTRIBUTE = 'editorial.distribute_magazine'
PERMISSIONS = (PREPARE, AUTHORIZE, RELEASE, DISTRIBUTE)
State = PublicationVersion.State
REFERENCE = 'magazine_publication'
AUDIENCE = 'AUTHENTICATED_ACCOUNT_ALLOWLIST'
REVIEW_FIELDS = ('media_rights', 'privacy', 'distribution_scope', 'release_evidence')
MAX_FILE_BYTES = 64 * 1024**2
MAX_RECIPIENTS = 100
MAX_GRANT_DAYS = 30
MAX_USER_ATTEMPTS = 12
MAX_GLOBAL_ATTEMPTS = 120


class PublicationConflict(ValueError):
    pass


class DeliveryLimit(Exception):
    pass


def simulation_enabled():
    return settings.MAGAZINE_SIMULATION and settings.DEBUG


def actor_for(actor, permission):
    user = User.objects.select_for_update().get(pk=actor.pk)
    if not user.is_active or user.session_version != actor.session_version or not user.has_perm(permission):
        raise PermissionDenied
    return user


def published_files(custody):
    files = expected_inventory(custody)
    count = custody.job.page_count
    require(type(count) is int and 5 <= count <= 60, 'Missing fixed-page qualification.')
    allowed = {'magazine.pdf': 'application/pdf', **{f'page-{i:02}.png': 'image/png' for i in range(1, count + 1)}}
    require(set(files) == set(allowed) | {'caption.txt'}
            and all(files[name]['mime'] == mime and 0 < files[name]['size'] <= MAX_FILE_BYTES
                    for name, mime in allowed.items()), 'Invalid publication file inventory or size.')
    return {name: item for name, item in files.items() if name in allowed}


def binding(version, *, verify_bytes=False):
    custody = version.custody
    job = custody.job
    if (job.state != RenderJob.State.SUCCEEDED or job.purpose != RenderJob.Purpose.PUBLICATION
            or not downloadable(custody) or version.publication.issue_id != job.issue_id
            or (version.issue_version, version.decision_id, version.manifest_sha256) != (
                job.issue_version, job.decision_id, custody.manifest_sha256)
            or not ArtifactReference.objects.filter(version=custody, purpose=REFERENCE, reference_id=version.pk).exists()):
        raise PublicationConflict('Publication custody or approval binding is unavailable.')
    files = published_files(custody)
    store = PosixCustody()
    store.assert_ready()
    if verify_bytes:
        verify_version(store, custody)
    check_revision(job)
    if not downloadable(custody):
        raise PublicationConflict('Publication custody has expired.')
    return files


def record_decision(version, actor, action, request_id, reason, evidence=None):
    entry = PublicationDecision.objects.create(version=version, actor=actor, session_version=actor.session_version,
                                               request_id=request_id, action=action, reason=reason, evidence=evidence or {})
    audit(actor, 'magazine_' + action, version.pk, decision_id=str(entry.pk), issue_version=version.issue_version,
          manifest_sha256=version.manifest_sha256)
    return entry


def replay_decision(version, actor, action, request_id, reason, evidence):
    entry = version.decisions.filter(request_id=request_id).first()
    if not entry:
        return False
    if (entry.actor_id, entry.action, entry.reason, entry.evidence) != (actor.pk, action, reason, evidence):
        raise PublicationConflict('This publication operation ID is already in use.')
    return True


@transaction.atomic
def prepare(issue_id, custody_id, actor, request_id, reason):
    custody_lock()
    user = actor_for(actor, PREPARE)
    custody = ArtifactVersion.objects.filter(pk=custody_id, job__issue_id=issue_id,
                                            job__requested_by=user, job__purpose=RenderJob.Purpose.PUBLICATION).first()
    if custody is None:
        raise PublicationConflict('Select one of your verified publication renders.')
    job = custody.job
    publication, _ = MagazinePublication.objects.get_or_create(issue_id=issue_id)
    existing = publication.versions.filter(issue_version=job.issue_version).first()
    if existing:
        if existing.custody_id == custody_id and replay_decision(existing, user, 'prepare', request_id, reason, {}):
            return existing
        raise PublicationConflict('This issue revision already has a publication version.')
    previous = publication.versions.filter(released_at__isnull=False).order_by('-issue_version').first()
    if previous and (job.issue_version <= previous.issue_version or job.decision_id == previous.decision_id):
        raise PublicationConflict('A correction requires a new editorial revision and decision.')
    version = PublicationVersion.objects.create(publication=publication, custody=custody, prepared_by=user,
                                                supersedes=previous, issue_version=job.issue_version,
                                                decision_id=job.decision_id, manifest_sha256=custody.manifest_sha256)
    ArtifactReference.objects.create(version=custody, purpose=REFERENCE, reference_id=version.pk)
    binding(version, verify_bytes=True)
    record_decision(version, user, 'prepare', request_id, reason)
    return version


def independent(version, user):
    if (user.pk in (version.prepared_by_id, version.decision.actor_id, version.custody.job.requested_by_id,
                    version.publication.issue.created_by_id)
            or AuditEvent.objects.filter(actor=user, target_id=version.publication.issue_id, action__in=CONTRIBUTIONS).exists()):
        raise PermissionDenied('Publication authorization requires an independent staff account.')


def live_authorization(version, *, lock=False):
    decision = version.decisions.filter(action='authorize').select_related('actor').first()
    if decision is None:
        raise PublicationConflict('The independent publication authorization has been revoked.')
    authorizer = User.objects.select_for_update().get(pk=decision.actor_id) if lock else decision.actor
    if not authorizer.is_active or authorizer.session_version != decision.session_version or not authorizer.has_perm(AUTHORIZE):
        raise PublicationConflict('The independent publication authorization has been revoked.')
    return decision


def release(version, user, reason):
    if not simulation_enabled():
        raise PublicationConflict('Simulated release is disabled in this environment.')
    live_authorization(version, lock=True)
    prior = version.publication.versions.filter(released_at__isnull=False).order_by('-issue_version').first()
    if (prior.pk if prior else None) != version.supersedes_id:
        raise PublicationConflict('The correction no longer identifies the most recent released edition.')
    if prior and prior.state == State.RELEASED:
        prior.state = State.SUPERSEDED
        prior.save(update_fields=['state'])
        record_decision(prior, user, 'supersede', uuid4(), reason, {'replacement_id': str(version.pk)})
    version.released_at = timezone.now()
    version.state = State.RELEASED
    version.save(update_fields=['state', 'released_at'])


@transaction.atomic
def transition(issue_id, version_id, actor, *, action, request_id, reason, evidence):
    permission = {'request': PREPARE, 'authorize': AUTHORIZE, 'release': RELEASE,
                  'withdraw': RELEASE, 'reconcile': AUTHORIZE}[action]
    custody_lock()
    user = actor_for(actor, permission)
    version = PublicationVersion.objects.select_for_update().get(pk=version_id, publication__issue_id=issue_id)
    if replay_decision(version, user, action, request_id, reason, evidence):
        return version
    if action == 'request' and version.state == State.PREPARED and version.prepared_by_id == user.pk:
        if set(evidence) != set(REVIEW_FIELDS) or not all(isinstance(value, str) and value.strip() for value in evidence.values()):
            raise PublicationConflict('Record evidence references for all readiness items.')
        binding(version, verify_bytes=True)
        version.state = State.REQUESTED
    elif action == 'authorize' and version.state == State.REQUESTED:
        independent(version, user)
        if not version.decisions.filter(action='request').exists():
            raise PublicationConflict('The publication readiness request is missing.')
        binding(version, verify_bytes=True)
        version.state = State.AUTHORIZED
    elif action == 'release' and version.state == State.AUTHORIZED:
        independent(version, user)
        binding(version, verify_bytes=True)
        release(version, user, reason)
        record_decision(version, user, action, request_id, reason, evidence)
        return version
    elif action == 'withdraw' and version.state in (State.PREPARED, State.REQUESTED, State.AUTHORIZED, State.RELEASED):
        version.state = State.WITHDRAWN
    elif action == 'reconcile' and version.state == State.RELEASED and version.quarantined:
        independent(version, user)
        if not evidence.get('reconciliation'):
            raise PublicationConflict('Record the post-snapshot withdrawal reconciliation reference.')
        live_authorization(version, lock=True)
        binding(version, verify_bytes=True)
        version.quarantined = False
    else:
        raise PublicationConflict('This publication transition is unavailable.')
    version.save(update_fields=['state', 'quarantined'])
    record_decision(version, user, action, request_id, reason, evidence)
    return version


def can_deliver(version, *, lock=False):
    if not simulation_enabled() or version.state != State.RELEASED or version.quarantined:
        raise PublicationConflict('Controlled delivery is unavailable.')
    live_authorization(version, lock=lock)


@transaction.atomic
def change_recipient(issue_id, version_id, actor, *, account_id, action, days, request_id, reason):
    custody_lock()
    user = actor_for(actor, DISTRIBUTE)
    version = PublicationVersion.objects.select_for_update().get(pk=version_id, publication__issue_id=issue_id)
    previous = DistributionEvent.objects.filter(grant__version=version, request_id=request_id).select_related('grant').first()
    details = {'reason': reason, 'days': days, 'audience': AUDIENCE}
    if previous:
        if (previous.actor_id, previous.grant.recipient_id, previous.action, previous.details) != (user.pk, account_id, action, details):
            raise PublicationConflict('This distribution operation ID is already in use.')
        return previous.grant
    grant = version.recipients.filter(recipient_id=account_id).first()
    if action == 'grant':
        can_deliver(version, lock=True)
        binding(version)
        if grant or version.recipients.count() >= MAX_RECIPIENTS or not 1 <= days <= MAX_GRANT_DAYS:
            raise PublicationConflict('This edition cannot accept another grant for the account.')
        recipient = User.objects.filter(pk=account_id, is_active=True).first()
        if not recipient:
            raise PublicationConflict('The selected recipient is unavailable.')
        grant = PublicationRecipient.objects.create(version=version, recipient=recipient,
                     session_version=recipient.session_version, expires_at=timezone.now() + timedelta(days=days))
    elif action == 'revoke' and grant and not grant.revoked_at:
        grant.revoked_at = timezone.now()
        grant.save(update_fields=['revoked_at'])
    else:
        raise PublicationConflict('This recipient operation is unavailable.')
    DistributionEvent.objects.create(grant=grant, actor=user, action=action, request_id=request_id, details=details)
    audit(user, 'magazine_recipient_' + action, version.pk, grant_id=str(grant.pk))
    return grant


def recipient_grant(grant_id, user, *, lock=False):
    if lock:
        current = User.objects.select_for_update().get(pk=user.pk)
        if not current.is_active or current.session_version != user.session_version:
            raise PublicationConflict('Controlled delivery is unavailable.')
    grant = PublicationRecipient.objects.select_related('version__publication', 'version__custody__job').filter(
        pk=grant_id, recipient=user, recipient__is_active=True, recipient__session_version=user.session_version,
        session_version=user.session_version, expires_at__gt=timezone.now(), revoked_at__isnull=True).first()
    if not grant:
        raise PublicationConflict('Controlled delivery is unavailable.')
    can_deliver(grant.version, lock=lock)
    return grant


@transaction.atomic
def reserve_download(grant_id, user, name):
    if name != 'magazine.pdf' and not PAGE_NAME.fullmatch(name):
        raise PublicationConflict('Controlled delivery is unavailable.')
    grant = recipient_grant(grant_id, user)
    with connection.cursor() as cursor:
        cursor.execute('SELECT pg_advisory_xact_lock(%s, %s)', [62136, 5])
    window = DistributionEvent.objects.filter(action='attempt', created_at__gte=timezone.now() - timedelta(minutes=1))
    attempts = window.aggregate(total=Count('pk'), recipient=Count('pk', filter=Q(actor=user)))
    if attempts['total'] >= MAX_GLOBAL_ATTEMPTS or attempts['recipient'] >= MAX_USER_ATTEMPTS:
        raise DeliveryLimit
    DistributionEvent.objects.create(grant=grant, actor=user, action='attempt', details={'artifact': name})
    return grant


@transaction.atomic
def record_delivery(grant_id, user, name, digest):
    custody_lock()
    grant = recipient_grant(grant_id, user, lock=True)
    files = binding(grant.version)
    if name not in files or files[name]['sha256'] != digest:
        raise PublicationConflict('Controlled delivery is unavailable.')
    DistributionEvent.objects.create(grant=grant, actor=user, action='stream_started',
                                     details={'artifact': name, 'sha256': digest, 'channel': 'SIMULATED_AUTHENTICATED'})


def quarantine_restored_publications():
    """Called under the custody lock before removing restore quarantine."""
    for version in PublicationVersion.objects.filter(state=State.RELEASED).select_related('publication', 'custody__job').iterator():
        custody = version.custody
        require(custody.job.purpose == RenderJob.Purpose.PUBLICATION and custody.job.issue_id == version.publication.issue_id
                and custody.manifest_sha256 == version.manifest_sha256 and custody.job.decision_id == version.decision_id
                and custody.job.issue_version == version.issue_version
                and ArtifactReference.objects.filter(version=custody, purpose=REFERENCE, reference_id=version.pk).exists(),
                'Restored publication binding is inconsistent.')
        published_files(custody)
    PublicationVersion.objects.filter(state=State.RELEASED).update(quarantined=True)
