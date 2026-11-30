import uuid
from django.conf import settings
from django.db import models
from django.db.models import Q


class Issue(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    number = models.PositiveIntegerField(unique=True)
    week_start = models.DateField(unique=True)
    grid_day = models.DateField()
    picks_title = models.CharField(max_length=120, default="BUGY'S PICKS")
    picks_byline = models.CharField(max_length=150, blank=True, default='')
    picks_intro = models.TextField(blank=True, default='')
    cover_accent = models.CharField(max_length=7, default='#FFD400')
    cover_name = models.CharField(max_length=150, blank=True, default='')
    cover_subtitle = models.CharField(max_length=250, blank=True, default='')
    cover_lines = models.JSONField(default=list, blank=True)
    cover_photo = models.ForeignKey('catalog.MediaAsset', null=True, blank=True, on_delete=models.PROTECT, related_name='+')
    headshot = models.ForeignKey('catalog.MediaAsset', null=True, blank=True, on_delete=models.PROTECT, related_name='+')
    grid_configuration = models.JSONField(default=dict, blank=True)
    feature_title = models.CharField(max_length=150, blank=True, default='')
    feature_subtitle = models.CharField(max_length=250, blank=True, default='')
    feature_kicker = models.CharField(max_length=150, blank=True, default='')
    feature_tips = models.JSONField(default=list, blank=True)
    sponsor = models.ForeignKey('catalog.Sponsor', null=True, blank=True, on_delete=models.PROTECT, related_name='+')
    sponsor_logo = models.ForeignKey('catalog.MediaAsset', null=True, blank=True, on_delete=models.PROTECT, related_name='+')
    website_label = models.CharField(max_length=250, blank=True, default='')
    whatsapp_label = models.CharField(max_length=250, blank=True, default='')
    submission_contact = models.CharField(max_length=250, blank=True, default='')
    version = models.PositiveIntegerField(default=1)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-week_start', 'id']
        constraints = [models.CheckConstraint(condition=Q(number__gte=1), name='editorial_issue_number_positive'), models.CheckConstraint(condition=Q(version__gte=1), name='editorial_issue_version_positive')]


class IssueEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    issue = models.ForeignKey(Issue, on_delete=models.PROTECT, related_name='entries')
    occurrence = models.ForeignKey('events.Occurrence', on_delete=models.PROTECT)
    occurrence_version = models.PositiveIntegerField()
    rank = models.PositiveSmallIntegerField(null=True, blank=True)
    why_go = models.CharField(max_length=500, blank=True, default='')
    curator_playing = models.BooleanField(default=False)
    paid_feature = models.BooleanField(default=False)

    class Meta:
        ordering = ['rank', 'id']
        constraints = [
            models.UniqueConstraint(fields=['issue','occurrence'], name='editorial_issue_occurrence_unique'),
            models.UniqueConstraint(fields=['issue','rank'], name='editorial_issue_rank_unique'),
            models.CheckConstraint(condition=Q(rank__isnull=True) | Q(rank__gte=1,rank__lte=7), name='editorial_issue_rank_range'),
        ]


class ComingUp(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    issue = models.ForeignKey(Issue, on_delete=models.PROTECT, related_name='teasers')
    date = models.DateField()
    name = models.CharField(max_length=200)
    place = models.CharField(max_length=200)
    category = models.ForeignKey('catalog.Category', on_delete=models.PROTECT)
    source = models.CharField(max_length=500)
    position = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ['position', 'id']
        constraints = [models.UniqueConstraint(fields=['issue', 'position'], name='editorial_teaser_position_unique'), models.CheckConstraint(condition=Q(position__gte=1, position__lte=30), name='editorial_teaser_position_range')]


class RenderJob(models.Model):
    class Purpose(models.TextChoices):
        PREVIEW = 'PREVIEW'
        PUBLICATION = 'PUBLICATION'

    class State(models.TextChoices):
        QUEUED = 'QUEUED'
        RUNNING = 'RUNNING'
        SUCCEEDED = 'SUCCEEDED'
        FAILED = 'FAILED'
        EXPIRED = 'EXPIRED'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    issue = models.ForeignKey(Issue, on_delete=models.PROTECT, related_name='+')
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    request_id = models.UUIDField()
    purpose = models.CharField(max_length=11, choices=Purpose.choices, default=Purpose.PREVIEW)
    session_version = models.PositiveIntegerField()
    issue_version = models.PositiveIntegerField()
    decision = models.ForeignKey('accounts.AuditEvent', on_delete=models.PROTECT, related_name='+')
    fingerprint = models.CharField(max_length=64)
    snapshot_sha256 = models.CharField(max_length=64)
    bundle_sha256 = models.CharField(max_length=64, blank=True, default='')
    bundle_size = models.PositiveIntegerField(null=True)
    state = models.CharField(max_length=10, choices=State.choices, default=State.QUEUED)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True)
    finished_at = models.DateTimeField(null=True)
    attempt = models.UUIDField(null=True, unique=True)
    runner = models.CharField(max_length=64, blank=True, default='')
    image_id = models.CharField(max_length=71, blank=True, default='')
    failure = models.CharField(max_length=32, blank=True, default='')
    manifest_sha256 = models.CharField(max_length=64, blank=True, default='')
    page_count = models.PositiveSmallIntegerField(null=True)

    class Meta:
        indexes = [
            models.Index(fields=['state', 'created_at'], name='render_job_queue_idx'),
            models.Index(fields=['requested_by', 'issue', '-created_at'], name='render_job_history_idx'),
            models.Index(fields=['requested_by', 'created_at'], name='render_job_quota_idx'),
        ]
        constraints = [
            models.UniqueConstraint(fields=['requested_by', 'issue', 'request_id'], name='render_job_request_unique'),
            models.CheckConstraint(condition=(
                Q(state='QUEUED', attempt__isnull=True, started_at__isnull=True, finished_at__isnull=True)
                | Q(state='RUNNING', attempt__isnull=False, started_at__isnull=False, finished_at__isnull=True)
                | Q(state__in=['SUCCEEDED', 'FAILED', 'EXPIRED'], attempt__isnull=False,
                    started_at__isnull=False, finished_at__isnull=False)
            ), name='render_job_lifecycle'),
        ]


class RenderArtifact(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    job = models.ForeignKey(RenderJob, on_delete=models.PROTECT, related_name='artifacts')
    name = models.CharField(max_length=32)
    mime = models.CharField(max_length=32)
    sha256 = models.CharField(max_length=64)
    size = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['job', 'name'], name='render_artifact_name_unique'),
            models.CheckConstraint(condition=Q(size__gt=0), name='render_artifact_nonempty'),
        ]


class ArtifactVersion(models.Model):
    class State(models.TextChoices):
        AVAILABLE = 'AVAILABLE'
        WITHDRAWN = 'WITHDRAWN'
        DELETE_PENDING = 'DELETE_PENDING'
        DELETING = 'DELETING'
        DELETED = 'DELETED'

    id = models.UUIDField(primary_key=True, editable=False)  # render attempt UUID
    job = models.OneToOneField(RenderJob, on_delete=models.PROTECT, related_name='custody')
    manifest = models.JSONField()
    manifest_sha256 = models.CharField(max_length=64)
    size = models.PositiveBigIntegerField()
    registered_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(null=True)
    state = models.CharField(max_length=16, choices=State.choices, default=State.AVAILABLE)
    held = models.BooleanField(default=False)
    revision = models.PositiveIntegerField(default=1)
    withdrawn_at = models.DateTimeField(null=True)
    deleted_at = models.DateTimeField(null=True)
    deletion_token = models.UUIDField(null=True, unique=True)

    class Meta:
        permissions = [('manage_artifact_custody', 'Manage private artifact custody')]
        indexes = [models.Index(fields=['state', 'expires_at'], name='custody_expiry_idx')]
        constraints = [models.CheckConstraint(condition=Q(size__gt=0), name='custody_version_nonempty')]


class ArtifactReference(models.Model):
    version = models.ForeignKey(ArtifactVersion, on_delete=models.PROTECT, related_name='references')
    purpose = models.CharField(max_length=64)
    reference_id = models.UUIDField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=['version', 'purpose', 'reference_id'], name='custody_reference_unique')]


class MagazinePublication(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    issue = models.OneToOneField(Issue, on_delete=models.PROTECT, related_name='publication')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        permissions = [
            ('prepare_magazine', 'Prepare controlled magazine editions'),
            ('authorize_magazine', 'Independently authorize controlled magazine editions'),
            ('release_magazine', 'Release and withdraw controlled magazine editions'),
            ('distribute_magazine', 'Manage magazine recipient access'),
        ]


class PublicationVersion(models.Model):
    class State(models.TextChoices):
        PREPARED = 'PREPARED'
        REQUESTED = 'REQUESTED'
        AUTHORIZED = 'AUTHORIZED'
        RELEASED = 'RELEASED'
        WITHDRAWN = 'WITHDRAWN'
        SUPERSEDED = 'SUPERSEDED'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    publication = models.ForeignKey(MagazinePublication, on_delete=models.PROTECT, related_name='versions')
    custody = models.OneToOneField(ArtifactVersion, on_delete=models.PROTECT)
    prepared_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    supersedes = models.ForeignKey('self', null=True, on_delete=models.PROTECT, related_name='+')
    issue_version = models.PositiveIntegerField()
    decision = models.ForeignKey('accounts.AuditEvent', on_delete=models.PROTECT, related_name='+')
    manifest_sha256 = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)
    state = models.CharField(max_length=10, choices=State.choices, default=State.PREPARED)
    released_at = models.DateTimeField(null=True)
    quarantined = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['publication', 'issue_version'], name='magazine_unique_revision'),
            models.UniqueConstraint(fields=['publication'], condition=Q(state='RELEASED'), name='magazine_one_release'),
            models.CheckConstraint(condition=(Q(state__in=['PREPARED', 'REQUESTED', 'AUTHORIZED'], released_at__isnull=True)
                                              | Q(state__in=['RELEASED', 'SUPERSEDED'], released_at__isnull=False)
                                              | Q(state='WITHDRAWN')), name='magazine_release_timestamp'),
        ]


class PublicationDecision(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    version = models.ForeignKey(PublicationVersion, on_delete=models.PROTECT, related_name='decisions')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    session_version = models.PositiveIntegerField()
    request_id = models.UUIDField()
    action = models.CharField(max_length=24)
    reason = models.CharField(max_length=500)
    evidence = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['version', 'request_id'], name='magazine_decision_replay')]
        indexes = [models.Index(fields=['version', '-created_at'], name='magazine_decision_history')]


class PublicationRecipient(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    version = models.ForeignKey(PublicationVersion, on_delete=models.PROTECT, related_name='recipients')
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    session_version = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['version', 'recipient'], name='magazine_recipient_unique')]


class DistributionEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    grant = models.ForeignKey(PublicationRecipient, on_delete=models.PROTECT, related_name='history')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    request_id = models.UUIDField(default=uuid.uuid4)
    action = models.CharField(max_length=20)
    details = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['grant', 'request_id'], name='magazine_distribution_replay')]
        indexes = [models.Index(fields=['action', '-created_at'], name='magazine_download_budget'),
                   models.Index(fields=['grant', '-created_at'], name='magazine_delivery_history')]
