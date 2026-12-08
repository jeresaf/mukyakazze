import uuid

from django.conf import settings
from django.db import models


class Stream(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    sequence = models.PositiveBigIntegerField(default=0)
    digest = models.CharField(max_length=64, default='0' * 64)
    source_epoch = models.PositiveBigIntegerField(default=0)
    permission_epoch = models.PositiveBigIntegerField(default=0)
    reconciled_epoch = models.PositiveBigIntegerField(default=0)
    acknowledged = models.PositiveBigIntegerField(default=0)
    acknowledged_digest = models.CharField(max_length=64, default='0' * 64)
    acknowledged_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(id=1), name='publishing_single_stream')]


class Subject(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    occurrence = models.OneToOneField('events.Occurrence', on_delete=models.PROTECT)
    active = models.ForeignKey('Revision', on_delete=models.PROTECT, null=True, related_name='+')

    class Meta:
        permissions = [
            ('prepare_event', 'Prepare reviewed public events'),
            ('authorize_event', 'Independently authorize public events'),
            ('release_event', 'Release and withdraw public events'),
        ]


class Revision(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name='revisions')
    number = models.PositiveIntegerField()
    predecessor = models.ForeignKey('self', on_delete=models.PROTECT, null=True)
    preparer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    source_digest = models.CharField(max_length=64)
    source_binding = models.JSONField()
    snapshot = models.JSONField()
    review = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['subject', 'number'], name='publishing_unique_revision')]


class Dependency(models.Model):
    revision = models.ForeignKey(Revision, on_delete=models.PROTECT, related_name='dependencies')
    kind = models.CharField(max_length=32)
    source_id = models.UUIDField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=['revision', 'kind', 'source_id'], name='publishing_unique_dependency')]
        indexes = [models.Index(fields=['kind', 'source_id'], name='publishing_dependency_idx')]


class Decision(models.Model):
    request_id = models.UUIDField(unique=True)
    revision = models.ForeignKey(Revision, on_delete=models.PROTECT, related_name='decisions')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True)
    generation = models.PositiveIntegerField(null=True)
    permission_epoch = models.PositiveBigIntegerField(null=True)
    action = models.CharField(max_length=16)
    reason = models.CharField(max_length=500)
    command_digest = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']


class Outbox(models.Model):
    sequence = models.PositiveBigIntegerField(primary_key=True)
    digest = models.CharField(max_length=64)
    entry = models.JSONField()


class MagazineStream(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    environment = models.CharField(max_length=57, blank=True, default='')
    sequence = models.PositiveBigIntegerField(default=0)
    digest = models.CharField(max_length=64, default='0' * 64)
    acknowledged = models.PositiveBigIntegerField(default=0)
    acknowledged_digest = models.CharField(max_length=64, default='0' * 64)
    acknowledged_at = models.DateTimeField(null=True)
    active = models.ForeignKey('MagazineRevision', on_delete=models.PROTECT, null=True, related_name='+')
    suspended = models.BooleanField(default=False)
    active_ordinal = models.PositiveBigIntegerField(default=0)

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(id=1), name='publishing_single_magazine_stream')]


class MagazineSubject(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    issue = models.OneToOneField('editorial.Issue', on_delete=models.PROTECT)

    class Meta:
        permissions = [
            ('prepare_public_magazine', 'Prepare public magazine editions'),
            ('authorize_public_magazine', 'Independently authorize public magazine editions'),
            ('release_public_magazine', 'Release and withdraw public magazine editions'),
            ('suspend_public_magazine', 'Suspend or resume public magazine delivery'),
        ]


class MagazineRevision(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    subject = models.ForeignKey(MagazineSubject, on_delete=models.PROTECT, related_name='revisions')
    predecessor = models.ForeignKey('self', on_delete=models.PROTECT, null=True)
    custody = models.ForeignKey('editorial.ArtifactVersion', on_delete=models.PROTECT)
    preparer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    source_binding = models.JSONField()
    snapshot = models.JSONField()
    snapshot_digest = models.CharField(max_length=64)
    review = models.JSONField()
    rights_until = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)


class MagazineDecision(models.Model):
    request_id = models.UUIDField(unique=True)
    revision = models.ForeignKey(MagazineRevision, on_delete=models.PROTECT, null=True, related_name='decisions')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True)
    generation = models.PositiveIntegerField(null=True)
    permission_epoch = models.PositiveBigIntegerField(null=True)
    action = models.CharField(max_length=16)
    reason = models.CharField(max_length=500)
    command_digest = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']


class MagazineOutbox(models.Model):
    sequence = models.PositiveBigIntegerField(primary_key=True)
    digest = models.CharField(max_length=64)
    entry = models.JSONField()
