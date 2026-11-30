"""Authenticated, requester-scoped rendering jobs and private downloads."""
from django.conf import settings
from django.db import transaction
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.exceptions import APIException, NotFound
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.serializers import StrictSerializer
from .bundle_api import CompilationAccess
from .models import Issue, RenderArtifact, RenderJob
from .render_jobs import RenderCapacity, State, check_revision, record, submit_job
from .render_storage import RenderIntegrityError, artifact_mime, verified_download
from .snapshot_contract import SnapshotConflict

FAILURES = {
    'APPROVAL_CHANGED': 'The approval or staff authorization changed. Check the current approval before requesting another render.',
    'INTEGRITY_FAILED': 'The inputs or generated files failed verification.',
    'RENDER_FAILED': 'The renderer could not produce an export. Check page fit and ask an operator if the problem persists.',
    'INTERRUPTED': 'An operator reconciled an interrupted render. Submit a new request to render again.',
}


class GatewayUnavailable(APIException):
    status_code = 503
    default_code = 'render_gateway_unavailable'
    default_detail = 'Rendering jobs are unavailable in this environment.'


class RenderInput(StrictSerializer):
    expected_version = serializers.IntegerField(min_value=1, max_value=2147483647)
    fingerprint = serializers.RegexField(r'\A[0-9a-f]{64}\Z')
    decision_id = serializers.UUIDField()
    request_id = serializers.UUIDField()


class ArtifactOutput(serializers.ModelSerializer):
    class Meta:
        model = RenderArtifact
        fields = ('name', 'mime', 'size', 'sha256')


class JobOutput(serializers.ModelSerializer):
    artifacts = serializers.SerializerMethodField()
    failure_message = serializers.SerializerMethodField()

    class Meta:
        model = RenderJob
        fields = ('id', 'issue_version', 'decision_id', 'fingerprint', 'snapshot_sha256', 'state',
                  'created_at', 'started_at', 'finished_at', 'page_count', 'failure_message', 'artifacts')

    def get_artifacts(self, job):
        if job.state != State.SUCCEEDED:
            return []
        return ArtifactOutput(sorted(job.artifacts.all(), key=lambda artifact: artifact.name), many=True).data

    def get_failure_message(self, job):
        return FAILURES.get(job.failure, '')


def conflict(message):
    return Response({'code': 'render_conflict', 'message': message}, status=409)


class RenderView(APIView):
    permission_classes = [CompilationAccess]
    parser_classes = [JSONParser]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not settings.RENDER_ARTIFACT_ROOT:
            raise GatewayUnavailable

    def jobs(self, request, issue_id):
        return RenderJob.objects.filter(issue_id=issue_id, requested_by=request.user)


class RenderJobs(RenderView):
    def get(self, request, issue_id):
        get_object_or_404(Issue.objects.only('pk'), pk=issue_id)
        query = self.jobs(request, issue_id).order_by('-created_at', '-id').prefetch_related('artifacts')
        pagination = PageNumberPagination()
        page = pagination.paginate_queryset(query, request, view=self)
        return pagination.get_paginated_response(JobOutput(page, many=True).data)

    def post(self, request, issue_id):
        data = RenderInput(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            job = submit_job(actor=request.user, issue_id=issue_id, **data.validated_data)
        except Issue.DoesNotExist:
            raise NotFound('Issue not found.')
        except SnapshotConflict as exc:
            return conflict(str(exc))
        except RenderCapacity as exc:
            return Response({'code': 'render_capacity', 'message': str(exc)}, status=429)
        return Response(JobOutput(job).data, status=202)


class RenderStatus(RenderView):
    def get(self, request, issue_id, job_id):
        return Response(JobOutput(get_object_or_404(self.jobs(request, issue_id), pk=job_id)).data)


class RenderDownload(RenderView):
    def get(self, request, issue_id, job_id, name):
        job = get_object_or_404(self.jobs(request, issue_id), pk=job_id)
        if job.state != State.SUCCEEDED or not artifact_mime(name):
            raise NotFound
        artifact = get_object_or_404(job.artifacts, name=name)
        try:
            data = verified_download(job, artifact)
        except (RenderIntegrityError, OSError):
            record(job, 'artifact_unavailable', request.user, artifact=name)
            return conflict('The artifact failed verification. Contact the rendering operator.')
        try:
            with transaction.atomic():
                # Fence the response against expiry and recheck live approval and
                # permissions after the potentially slow file verification.
                current = get_object_or_404(self.jobs(request, issue_id).select_for_update(), pk=job_id,
                                            state=State.SUCCEEDED, attempt=job.attempt)
                check_revision(current)
                record(current, 'artifact_retrieved', request.user, artifact=name, sha256=artifact.sha256)
            response = FileResponse(data, as_attachment=True, filename=name, content_type=artifact.mime)
            response['Cache-Control'] = 'private, no-store'
            response['X-Content-Type-Options'] = 'nosniff'
            response['X-Snapshot-SHA256'] = job.snapshot_sha256
            response['X-Artifact-SHA256'] = artifact.sha256
            return response
        except SnapshotConflict as exc:
            data.close()
            return conflict(str(exc))
        except BaseException:
            data.close()
            raise
