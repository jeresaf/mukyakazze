from django.core.exceptions import PermissionDenied
from django.db import OperationalError
from django.db.models import Q
from django.http import HttpResponse
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.serializers import StrictSerializer
from events.models import Occurrence
from .models import Revision, Stream, Subject
from .service import PERMISSIONS, approved, command, has, independent, state
from .source import Conflict, record, staged_bytes

PUBLIC_PERMISSIONS = set(PERMISSIONS.values())


class Review(StrictSerializer):
    rights = serializers.CharField(max_length=500)
    privacy = serializers.CharField(max_length=500)


class Command(StrictSerializer):
    action = serializers.ChoiceField(choices=PERMISSIONS)
    reason = serializers.CharField(max_length=500)
    request_id = serializers.UUIDField()
    revision = serializers.UUIDField(required=False)
    source_digest = serializers.RegexField(r'^[a-f0-9]{64}$', required=False)
    review = Review(required=False)
    image = serializers.BooleanField(required=False)

    def validate(self, values):
        base = {'action', 'reason', 'request_id'}
        required = {'source_digest', 'review', 'image'} if values['action'] == 'prepare' else {'revision'}
        if set(values) != base | required:
            raise serializers.ValidationError('Command fields do not match the requested action.')
        return values


class Staff(APIView):
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not any(has(request.user, permission) for permission in PUBLIC_PERMISSIONS):
            self.permission_denied(request)


class Events(Staff):
    def get(self, request):
        rows = Occurrence.objects.select_related('event').filter(
            Q(status='VERIFIED', is_cancelled=False) | Q(subject__isnull=False))
        return Response({'events': [{'id': row.pk, 'title': row.event.title, 'starts_at': row.starts_at}
                                    for row in rows.order_by('starts_at', 'pk')[:100]]})


class Publication(Staff):
    def get(self, request, pk):
        if not Occurrence.objects.filter(pk=pk).exists():
            return Response(status=404)
        try:
            row, verification, snapshot, source_digest, _, _ = record(pk)
            preview = {'snapshot': snapshot, 'source_digest': source_digest, 'image_available': bool(row.poster_id)}
        except Conflict:
            preview = None
        subject = Subject.objects.filter(occurrence_id=pk).first()
        stream = Stream.objects.get(pk=1)
        selected = request.query_params.get('revision')
        selected = serializers.UUIDField().run_validation(selected) if selected is not None else None
        revisions = []
        if subject:
            ordered = subject.revisions.order_by('-number')
            latest = ordered.values_list('pk', flat=True).first()
            candidates = ordered.filter(pk=selected) if selected else ordered[:50]
            for revision in candidates:
                history = revision.decisions.values('action', 'reason', 'actor_id', 'created_at')
                current = (history.last() or {}).get('action')
                available = []
                if subject.active_id == revision.pk:
                    available.append('withdraw')
                if preview and preview['source_digest'] == revision.source_digest and latest == revision.pk:
                    if current == 'prepare' and revision.preparer_id == request.user.pk:
                        available.append('submit')
                    if current in ('submit', 'approve'):
                        try:
                            independent(request.user, row, verification, revision)
                        except PermissionDenied:
                            pass
                        else:
                            if current == 'submit':
                                available.extend(('approve', 'reject'))
                            elif has(request.user, PERMISSIONS['release']):
                                approval = approved(stream, revision)
                                if approval and approval.actor_id != request.user.pk and subject.active_id == revision.predecessor_id:
                                    available.append('release')
                revisions.append({
                    'id': revision.pk, 'number': revision.number, 'state': current,
                    'snapshot': revision.snapshot, 'source_digest': revision.source_digest, 'review': revision.review,
                    'history': list(history[:100]),
                    'actions': [action for action in available if has(request.user, PERMISSIONS[action])],
                })
        if selected and not revisions:
            return Response(status=404)
        return Response({
            'preview': preview, 'revisions': revisions, 'active': subject.active_id if subject else None,
            'actions': [action for action, permission in PERMISSIONS.items() if has(request.user, permission)],
            'synchronization': {'sequence': stream.sequence, 'acknowledged': stream.acknowledged,
                                'acknowledged_at': stream.acknowledged_at,
                                'dependency_changes_pending': stream.source_epoch != stream.reconciled_epoch},
        })

    def post(self, request, pk):
        data = Command(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            revision = command(request, pk, data.validated_data)
        except Conflict as error:
            return Response({'message': str(error)}, status=409)
        except OperationalError:
            return Response({'message': 'Publication inputs are busy. Refresh and retry.'}, status=503)
        except (ValueError, OSError):
            return Response({'message': 'Publication evidence or derivative storage is unavailable.'}, status=409)
        return Response({'id': revision.pk, 'state': state(revision)})


class PreviewImage(Staff):
    def get(self, request, pk, revision):
        candidate = Revision.objects.filter(pk=revision, subject__occurrence_id=pk).first()
        image = candidate.snapshot['image'] if candidate else None
        if image is None:
            return Response(status=404)
        try:
            data = staged_bytes(image)
        except (Conflict, ValueError, OSError):
            return Response(status=404)
        return HttpResponse(data, content_type='image/png', headers={'Cache-Control': 'private, no-store'})
