"""Publication staff and recipient routes have separate query and permission boundaries."""
from types import SimpleNamespace

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.serializers import StrictSerializer
from accounts.strong_auth import require_step_up
from .custody import custody_lock, open_download
from .models import (ArtifactVersion, DistributionEvent, Issue, MagazinePublication, PublicationDecision,
                     PublicationRecipient, PublicationVersion, RenderJob)
from .publication import (AUDIENCE, AUTHORIZE, DISTRIBUTE, MAX_GRANT_DAYS, PERMISSIONS, PREPARE, RELEASE,
                          DeliveryLimit, PublicationConflict, State, binding, can_deliver, change_recipient,
                          prepare, published_files, record_delivery, reserve_download, simulation_enabled, transition)
from .render_api import JobOutput, RenderInput
from .render_jobs import RenderCapacity, submit_job
from .render_storage import RenderIntegrityError
from .snapshot_contract import SnapshotConflict


class Confirmation(StrictSerializer):
    request_id = serializers.UUIDField()
    reason = serializers.CharField(min_length=3, max_length=500)
    confirmed = serializers.BooleanField()


class PrepareInput(Confirmation):
    custody_id = serializers.UUIDField()


class EvidenceInput(StrictSerializer):
    media_rights = serializers.CharField(min_length=3, max_length=300, required=False)
    privacy = serializers.CharField(min_length=3, max_length=300, required=False)
    distribution_scope = serializers.CharField(min_length=3, max_length=300, required=False)
    release_evidence = serializers.CharField(min_length=3, max_length=300, required=False)
    reconciliation = serializers.CharField(min_length=3, max_length=300, required=False)


class TransitionInput(Confirmation):
    action = serializers.ChoiceField(choices=('request', 'authorize', 'release', 'withdraw', 'reconcile'))
    evidence = EvidenceInput(default=dict)


class RecipientInput(Confirmation):
    action = serializers.ChoiceField(choices=('grant', 'revoke'))
    account_id = serializers.UUIDField()
    days = serializers.IntegerField(min_value=1, max_value=MAX_GRANT_DAYS, default=7)


class EditionOutput(serializers.ModelSerializer):
    issue_number = serializers.IntegerField(source='publication.issue.number')
    issue_id = serializers.UUIDField(source='publication.issue_id')

    class Meta:
        model = PublicationVersion
        fields = ('id', 'issue_id', 'issue_number', 'issue_version', 'state', 'custody_id', 'decision_id',
                  'supersedes_id', 'prepared_by_id', 'manifest_sha256', 'created_at', 'released_at', 'quarantined')


class DecisionOutput(serializers.ModelSerializer):
    class Meta:
        model = PublicationDecision
        fields = ('id', 'actor_id', 'action', 'reason', 'evidence', 'created_at')


class GrantOutput(serializers.ModelSerializer):
    class Meta:
        model = PublicationRecipient
        fields = ('id', 'recipient_id', 'expires_at', 'revoked_at', 'created_at')


class DeliveryOutput(serializers.ModelSerializer):
    class Meta:
        model = DistributionEvent
        fields = ('id', 'grant_id', 'actor_id', 'action', 'details', 'created_at')


def paginate(request, rows, output):
    paginator = PageNumberPagination()
    return paginator.get_paginated_response(output(paginator.paginate_queryset(rows, request), many=True).data)


def values_for(serializer_type, request):
    data = serializer_type(data=request.data)
    data.is_valid(raise_exception=True)
    values = dict(data.validated_data)
    if 'confirmed' in values and not values.pop('confirmed'):
        raise PublicationConflict('Review and confirm this operation.')
    return values


def staff_versions():
    return PublicationVersion.objects.select_related('publication__issue').order_by('-created_at', '-id')


class PublicationStaff(APIView):
    parser_classes = [JSONParser]
    required = PERMISSIONS

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not request.user.is_active or not any(request.user.has_perm(perm) for perm in self.required):
            self.permission_denied(request)

    def handle_exception(self, exc):
        if isinstance(exc, (PublicationVersion.DoesNotExist, MagazinePublication.DoesNotExist, Issue.DoesNotExist)):
            exc = NotFound()
        if isinstance(exc, (PublicationConflict, SnapshotConflict)):
            response = Response({'message': str(exc)}, status=409)
            response.exception = True
            return response
        if isinstance(exc, (OSError, RenderIntegrityError)):
            response = Response({'message': 'Publication artifact verification is unavailable.'}, status=409)
            response.exception = True
            return response
        if isinstance(exc, RenderCapacity):
            response = Response({'message': str(exc)}, status=429)
            response.exception = True
            return response
        return super().handle_exception(exc)


class PublicationIndex(PublicationStaff):
    def get(self, request):
        response = paginate(request, staff_versions(), EditionOutput)
        response.data['simulation_enabled'] = simulation_enabled()
        return response


class IssuePublications(PublicationStaff):
    def get(self, request, issue_id):
        response = paginate(request, staff_versions().filter(publication__issue_id=issue_id), EditionOutput)
        response.data['simulation_enabled'] = simulation_enabled()
        return response

    def post(self, request, issue_id):
        if not request.user.has_perm(PREPARE):
            self.permission_denied(request)
        return Response(EditionOutput(prepare(issue_id, actor=request.user, **values_for(PrepareInput, request))).data, status=201)


class PublicationRenders(PublicationStaff):
    required = (PREPARE,)

    def get(self, request, issue_id):
        rows = RenderJob.objects.filter(issue_id=issue_id, requested_by=request.user, purpose=RenderJob.Purpose.PUBLICATION)
        return paginate(request, rows.select_related('custody').prefetch_related('artifacts').order_by('-created_at', '-id'), JobOutput)

    def post(self, request, issue_id):
        if not settings.RENDER_ARTIFACT_ROOT:
            raise PublicationConflict('Rendering custody is unavailable.')
        job = submit_job(actor=request.user, issue_id=issue_id, purpose=RenderJob.Purpose.PUBLICATION,
                         **values_for(RenderInput, request))
        return Response(JobOutput(job).data, status=202)


class PublicationDetail(PublicationStaff):
    def get(self, request, issue_id, version_id):
        version = get_object_or_404(staff_versions(), pk=version_id, publication__issue_id=issue_id)
        return Response({**EditionOutput(version).data,
                         'history': DecisionOutput(version.decisions.order_by('-created_at', '-id')[:25], many=True).data})

    def post(self, request, issue_id, version_id):
        values = values_for(TransitionInput, request)
        action, evidence = values['action'], values['evidence']
        if action in ('authorize', 'release', 'withdraw', 'reconcile'):
            require_step_up(request)
        valid = {'request': {'media_rights', 'privacy', 'distribution_scope', 'release_evidence'},
                 'reconcile': {'reconciliation'}}.get(action, set())
        if set(evidence) != valid:
            raise PublicationConflict('Supply the evidence references required for this operation.')
        return Response(EditionOutput(transition(issue_id, version_id, request.user, **values)).data)


class PublicationReadiness(PublicationStaff):
    @transaction.atomic
    def get(self, request, issue_id, version_id):
        custody_lock()
        version = get_object_or_404(staff_versions(), pk=version_id, publication__issue_id=issue_id)
        facts = version.decisions.filter(action='request').values_list('evidence', flat=True).first() or {}
        binding(version, verify_bytes=True)
        return Response({'current_approval': True, 'artifact_integrity': True, 'fixed_page_fit': True,
                         'audience': AUDIENCE, 'evidence_references': facts, 'simulation_enabled': simulation_enabled()})


class PublicationRecipients(PublicationStaff):
    required = (DISTRIBUTE,)

    def get(self, request, issue_id, version_id):
        version = get_object_or_404(staff_versions(), pk=version_id, publication__issue_id=issue_id)
        return paginate(request, version.recipients.order_by('-created_at', '-id'), GrantOutput)

    def post(self, request, issue_id, version_id):
        require_step_up(request)
        return Response(GrantOutput(change_recipient(issue_id, version_id, request.user,
                                                     **values_for(RecipientInput, request))).data)


class PublicationHistory(PublicationStaff):
    required = (DISTRIBUTE,)

    def get(self, request, issue_id, version_id):
        rows = DistributionEvent.objects.filter(grant__version_id=version_id, grant__version__publication__issue_id=issue_id)
        return paginate(request, rows.order_by('-created_at', '-id'), DeliveryOutput)


class ReceiptOutput(serializers.Serializer):
    id = serializers.UUIDField()
    version_id = serializers.UUIDField()
    issue_number = serializers.IntegerField(source='version.publication.issue.number')
    issue_version = serializers.IntegerField(source='version.issue_version')
    expires_at = serializers.DateTimeField()
    files = serializers.SerializerMethodField()

    def get_files(self, grant):
        try:
            can_deliver(grant.version)
            return [dict(name=item['name'], mime=item['mime'], size=item['size'], sha256=item['sha256'])
                    for item in published_files(grant.version.custody).values()]
        except (PublicationConflict, RenderIntegrityError):
            return []


class ReceivedEditions(APIView):
    def get(self, request):
        if not simulation_enabled():
            raise NotFound()
        now = timezone.now()
        rows = PublicationRecipient.objects.filter(
                Q(version__custody__expires_at__isnull=True) | Q(version__custody__expires_at__gt=now),
                recipient=request.user, session_version=request.user.session_version,
                expires_at__gt=now, revoked_at__isnull=True, version__state=State.RELEASED,
                version__quarantined=False, version__custody__state=ArtifactVersion.State.AVAILABLE,
                version__custody__job__purpose=RenderJob.Purpose.PUBLICATION)
        return paginate(request, rows.select_related('version__publication__issue', 'version__custody__job')
                        .order_by('-created_at', '-id'), ReceiptOutput)


class ReceivedArtifact(APIView):
    def get(self, request, grant_id, name):
        data = None
        try:
            grant = reserve_download(grant_id, request.user, name)
            job = grant.version.custody.job
            files = published_files(grant.version.custody)
            if name not in files:
                raise NotFound()
            # published_files checked the current artifact rows against the custody manifest.
            artifact = SimpleNamespace(**files[name])
            data = open_download(job, artifact, inventory=set(files) | {'caption.txt'})
            record_delivery(grant_id, request.user, name, artifact.sha256)
            filename = f'mukyakazze-{grant.version.publication.issue.number}-v{grant.version.issue_version}-{name}'
            response = FileResponse(data, as_attachment=True, filename=filename, content_type=artifact.mime)
            response['Cache-Control'] = 'private, no-store'
            response['X-Content-Type-Options'] = 'nosniff'
            response['X-Artifact-SHA256'] = artifact.sha256
            response['X-Publication-Version'] = str(grant.version_id)
            data = None
            return response
        except DeliveryLimit:
            return Response({'message': 'Download limit reached. Try again shortly.'}, status=429)
        except (PublicationConflict, SnapshotConflict, RenderIntegrityError, PermissionDenied, OSError):
            raise NotFound() from None
        finally:
            if data is not None:
                data.close()
