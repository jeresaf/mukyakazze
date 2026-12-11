from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import OperationalError
from django.http import HttpResponse
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.serializers import StrictSerializer
from editorial.models import ArtifactVersion, Issue

from .magazine import PERMISSIONS, authorization, command, independent
from .magazine_source import verified_cover, verified_pdf
from .models import MagazineRevision, MagazineStream, Stream
from .service import has, state
from .source import Conflict


class Review(StrictSerializer):
    rights = serializers.CharField(max_length=500)
    privacy = serializers.CharField(max_length=500)
    redistribution = serializers.CharField(max_length=500)
    accessible_reading = serializers.CharField(max_length=500)


class Command(StrictSerializer):
    action = serializers.ChoiceField(choices=PERMISSIONS)
    request_id = serializers.UUIDField()
    reason = serializers.CharField(max_length=500)
    custody = serializers.UUIDField(required=False)
    review = Review(required=False)
    rights_until = serializers.DateTimeField(required=False)
    revision = serializers.UUIDField(required=False)
    snapshot_digest = serializers.RegexField(r'^[a-f0-9]{64}$', required=False)

    include_pdf = serializers.BooleanField(required=False)
    pdf_sha256 = serializers.RegexField(r'^[a-f0-9]{64}$', required=False)

    def validate(self, values):
        fields = {
            'prepare': {'custody', 'review', 'rights_until'},
            'approve': {'revision', 'snapshot_digest'}, 'reject': {'revision', 'snapshot_digest'},
            'release': {'revision'}, 'withdraw': {'revision'}, 'suspend': set(), 'resume': set(),
        }
        optional = {'prepare': {'include_pdf'}, 'approve': {'pdf_sha256'}}.get(values['action'], set())
        if set(values) - optional != {'action', 'request_id', 'reason'} | fields[values['action']]:
            raise serializers.ValidationError('Command fields do not match the requested action.')
        return values


class MagazineStaff(APIView):
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not any(has(request.user, permission) for permission in PERMISSIONS.values()):
            self.permission_denied(request)


class MagazineQueue(MagazineStaff):
    def get(self, request):
        issues = Issue.objects.order_by('-week_start').values('id', 'number', 'week_start')[:100]
        return Response({'issues': list(issues)})


class MagazinePublication(MagazineStaff):
    def get(self, request, pk):
        if not Issue.objects.filter(pk=pk).exists():
            return Response(status=404)
        renders = ArtifactVersion.objects.filter(job__issue_id=pk, job__purpose='PUBLICATION',
                                                  job__state='SUCCEEDED', state='AVAILABLE')
        selected = request.query_params.get('revision')
        selected = serializers.UUIDField().run_validation(selected) if selected is not None else None
        ordered = MagazineRevision.objects.filter(subject__issue_id=pk).select_related(
            'custody__job__issue', 'custody__job__decision',
        ).order_by('-created_at')
        revisions = list(ordered.filter(pk=selected) if selected else ordered[:50])
        if selected and not revisions:
            return Response(status=404)
        stream = MagazineStream.objects.get(pk=1)
        epoch = Stream.objects.values_list('permission_epoch', flat=True).get(pk=1)
        return Response({
            'public_pdf_enabled': settings.PUBLIC_MAGAZINE_PDF,
            'renders': list(renders.values('id', 'job__issue_version', 'manifest_sha256', 'registered_at')[:40]),
            'actions': [action for action, permission in PERMISSIONS.items() if has(request.user, permission)],
            'active': stream.active_id, 'suspended': stream.suspended,
            'synchronization': {'sequence': stream.sequence, 'acknowledged': stream.acknowledged,
                                'acknowledged_at': stream.acknowledged_at},
            'revisions': [{
                'id': item.pk, 'snapshot': item.snapshot, 'snapshot_digest': item.snapshot_digest,
                'review': item.review, 'rights_until': item.rights_until, 'binding': item.source_binding,
                'history': list(item.decisions.values('action', 'actor_id', 'reason', 'created_at')[:100]),
                'actions': self.actions(item, request.user, stream, epoch),
            } for item in revisions],
        })

    @staticmethod
    def actions(revision, user, stream, epoch):
        current = state(revision)
        if stream.active_id == revision.pk:
            return ['withdraw'] if has(user, PERMISSIONS['withdraw']) else []
        if current == 'prepare' and has(user, PERMISSIONS['approve']):
            try:
                independent(revision, user)
                return ['approve', 'reject']
            except PermissionDenied:
                return []
        if (current == 'approve' and has(user, PERMISSIONS['release'])
                and not stream.suspended and stream.active_id == revision.predecessor_id):
            try:
                approval = authorization(revision, epoch)
                if approval.actor_id != user.pk:
                    return ['release']
            except (Conflict, PermissionDenied):
                pass
        return []

    def post(self, request, pk):
        if not Issue.objects.filter(pk=pk).exists():
            return Response(status=404)
        data = Command(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            result = command(request, pk, data.validated_data)
        except Conflict as error:
            return Response({'message': str(error)}, status=409)
        except OperationalError:
            return Response({'message': 'Magazine inputs are busy. Refresh and retry.'}, status=503)
        except (ValueError, OSError):
            return Response({'message': 'Magazine evidence or derivative storage is unavailable.'}, status=409)
        return Response({'id': result.revision_id, 'action': result.action})


class CoverPreview(MagazineStaff):
    pdf = False

    def get(self, request, pk, revision):
        candidate = MagazineRevision.objects.filter(pk=revision, subject__issue_id=pk).first()
        if not candidate:
            return Response(status=404)
        try:
            content = (verified_pdf if self.pdf else verified_cover)(candidate.snapshot)
        except (ValueError, OSError):
            return Response(status=404)
        return HttpResponse(content, content_type='application/pdf' if self.pdf else 'image/png', headers={
            **({'Content-Disposition': 'attachment; filename=public-edition-review.pdf'} if self.pdf else {}),
            'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff',
        })
