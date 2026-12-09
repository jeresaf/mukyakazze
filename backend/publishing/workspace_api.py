"""Read-only staff queues over the existing public publication authorities."""
from datetime import datetime, timedelta, timezone as utc_timezone
from http.client import HTTPConnection, HTTPException
import json
import re

from django.conf import settings
from django.db.models import Count, Exists, F, OuterRef, Q, Subquery
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.serializers import StrictSerializer
from editorial.models import ArtifactVersion, Issue
from events.models import Occurrence

from .magazine import PERMISSIONS as MAGAZINE_PERMISSIONS
from .magazine_transport import MAGAZINE
from .models import Decision, MagazineDecision, MagazineRevision, MagazineStream, Revision, Stream
from .service import PERMISSIONS as EVENT_PERMISSIONS, has
from .transport import EVENTS, send
from .wire import key_bytes

STATUS_ACTIONS = {
    'prepared': ('prepare',),
    'awaiting_approval': ('submit',),
    'approved': ('approve',),
    'released': ('release',),
    'rejected': ('reject',),
    'superseded': ('supersede',),
    'withdrawn': ('withdraw', 'invalidate'),
}
PAGE_SIZE = 25


class QueueParameters(StrictSerializer):
    stream = serializers.ChoiceField(choices=('events', 'magazine'), required=False)
    status = serializers.ChoiceField(choices=('preparation', *STATUS_ACTIONS), required=False)
    q = serializers.CharField(max_length=120, required=False, allow_blank=True)
    page = serializers.IntegerField(min_value=1, max_value=400, required=False, default=1)


def access(user):
    streams = {}
    if settings.EVENT_PUBLICATION and any(has(user, permission) for permission in set(EVENT_PERMISSIONS.values())):
        streams['events'] = Stream
    if settings.PUBLIC_MAGAZINE and any(has(user, permission) for permission in set(MAGAZINE_PERMISSIONS.values())):
        streams['magazine'] = MagazineStream
    return streams


def revision_actions(stream):
    if stream == 'events':
        decisions = Decision.objects.filter(revision_id=OuterRef('pk'))
        model = Revision
    else:
        decisions = MagazineDecision.objects.filter(revision_id=OuterRef('pk')).exclude(action__in=('suspend', 'resume'))
        model = MagazineRevision
    return model.objects.annotate(last_action=Subquery(decisions.order_by('-pk').values('action')[:1]))


def revisions(stream):
    if stream == 'events':
        return revision_actions(stream).annotate(
            source_id=F('subject__occurrence_id'), title=F('subject__occurrence__event__title'),
        )
    return revision_actions(stream).annotate(source_id=F('subject__issue_id'), title=F('subject__issue__cover_name'))


def candidates(stream):
    if stream == 'events':
        pending = revision_actions(stream).filter(
            subject__occurrence_id=OuterRef('pk'), last_action__in=('prepare', 'submit', 'approve'),
        )
        return Occurrence.objects.filter(status='VERIFIED', is_cancelled=False).exclude(
            Exists(pending) | Q(subject__active__isnull=False),
        )
    renders = ArtifactVersion.objects.filter(
        job__issue_id=OuterRef('pk'), job__issue_version=OuterRef('version'),
        job__state='SUCCEEDED', job__purpose='PUBLICATION', state='AVAILABLE',
    ).filter(Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now()))
    pending = revision_actions(stream).filter(
        subject__issue_id=OuterRef('pk'), last_action__in=('prepare', 'approve', 'release'),
    )
    return Issue.objects.filter(Exists(renders)).exclude(Exists(pending))


def statuses(stream):
    return {**STATUS_ACTIONS, **({'awaiting_approval': ('prepare',), 'prepared': ()} if stream == 'magazine' else {})}


def revision_counts(stream):
    # Group on the latest action once per revision. Separate filtered counts
    # would each execute the correlated decision lookup.
    by_action = dict(
        revision_actions(stream).order_by().values_list('last_action').annotate(total=Count('pk')),
    )
    return {label: sum(by_action.get(action, 0) for action in actions)
            for label, actions in statuses(stream).items() if actions}


def telemetry(model):
    record = model.objects.get(pk=1)
    last_ack = record.acknowledged_at
    recent = last_ack and timezone.now() - timedelta(seconds=30) < last_ack <= timezone.now()
    return {
        'sequence': record.sequence,
        'acknowledged': record.acknowledged,
        'acknowledged_at': last_ack,
        'pending': record.sequence - record.acknowledged,
        'transport': 'recent_acknowledgement' if recent else 'unconfirmed',
        'suspended': getattr(record, 'suspended', False),
        'active_revision': getattr(record, 'active_id', None),
    }


class Workspace(APIView):
    def get(self, request):
        streams = access(request.user)
        if not streams:
            self.permission_denied(request)
        parameters = QueueParameters(data=request.query_params)
        parameters.is_valid(raise_exception=True)
        query = parameters.validated_data
        stream = query.get('stream')
        if stream is None:
            if request.query_params:
                raise ValidationError('Choose a publication stream to filter its queue.')
            summary = {}
            for name, model in streams.items():
                summary[name] = {
                    'counts': {'preparation': candidates(name).count(), **revision_counts(name)},
                    'synchronization': telemetry(model),
                }
            return Response({'streams': summary}, headers={'Cache-Control': 'private, no-store'})
        if stream not in streams:
            self.permission_denied(request)

        status = query.get('status', 'preparation')
        if status == 'preparation':
            title_field = 'event__title' if stream == 'events' else 'cover_name'
            rows = candidates(stream).annotate(source_id=F('pk'), title=F(title_field))
            fields = ('source_id', 'title')
            order = ('title', 'pk')
        else:
            actions = statuses(stream)[status]
            rows = revisions(stream).filter(last_action__in=actions)
            fields = ('source_id', 'title', 'id', 'last_action', 'created_at')
            order = ('-created_at', 'pk')
        if query.get('q'):
            rows = rows.filter(title__icontains=query['q'])
        start = (query['page'] - 1) * PAGE_SIZE
        page = list(rows.order_by(*order).values(*fields)[start:start + PAGE_SIZE + 1])
        return Response({'rows': page[:PAGE_SIZE], 'page': query['page'],
                         'has_next': query['page'] < 400 and len(page) > PAGE_SIZE},
                        headers={'Cache-Control': 'private, no-store'})


class ProjectionStatus(APIView):
    def get(self, request, stream):
        if stream not in access(request.user):
            self.permission_denied(request)
        profile, variable = ((EVENTS, 'MUK_EVENT_PUBLICATION_KEY') if stream == 'events'
                             else (MAGAZINE, 'MUK_PUBLIC_MAGAZINE_KEY'))
        try:
            observation = send(key_bytes(variable), {'kind': 'observe'}, profile, timeout=.5)
        except (OSError, ValueError, KeyError, HTTPException, OverflowError, TypeError):
            payload = {'transport': 'unavailable', 'projection': 'unconfirmed', 'recovery': 'unconfirmed'}
        else:
            issued = observation['issuedAt']
            payload = {
                'transport': 'authenticated',
                'projection': ('fresh' if observation['fresh'] else
                               'suspended' if observation['suspended'] else 'unavailable'),
                'recovery': ('quarantined' if observation['quarantine'] else
                             'catching_up' if observation['sequence'] != observation['target'] else
                             'current' if observation['fresh'] else 'unconfirmed'),
                'sequence': observation['sequence'],
                'verified_at': datetime.fromtimestamp(issued / 1000, tz=utc_timezone.utc) if issued is not None else None,
            }
        return Response(payload, headers={'Cache-Control': 'private, no-store'})


class PublicRevisionStatus(APIView):
    """Probe the disposable public API using only an approved revision identity."""

    def get(self, request, stream, source_id, revision_id):
        if stream not in access(request.user):
            self.permission_denied(request)
        row = revisions(stream).filter(source_id=source_id, pk=revision_id).first()
        if row is None:
            return Response(status=404)
        if row.last_action not in ('release', 'supersede', 'withdraw', 'invalidate'):
            return self.result('not_released')

        magazine = stream == 'magazine'
        reviewed = row.snapshot['detail' if magazine else 'event']
        slug = reviewed.get('slug', '')
        if not isinstance(slug, str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', slug) or len(slug) > 64:
            return self.result('unconfirmed')
        noun = 'editions' if magazine else 'events'
        client = HTTPConnection('127.0.0.1', 3191, timeout=.5)
        try:
            client.request('GET', f'/api/public/v1/{noun}/{slug}')
            response = client.getresponse()
            if response.status not in (200, 404):
                return self.result('unconfirmed')
            encoded = response.read(65_537)
            if len(encoded) > 65_536:
                return self.result('unconfirmed')
            payload = json.loads(encoded)
            if not isinstance(payload, dict) or payload.get('version') != 1:
                return self.result('unconfirmed')
            if response.status == 404:
                if payload.get('error') != 'not_found':
                    return self.result('unconfirmed')
                return self.result('withdrawal_confirmed' if row.last_action != 'release' else 'not_visible')
            visible = payload['edition' if magazine else 'event']
            if not isinstance(visible, dict) or visible.get('slug') != slug:
                return self.result('unconfirmed')
            if visible != reviewed:
                return self.result('withdrawal_confirmed' if row.last_action != 'release' else 'different_revision')
            if row.last_action == 'release':
                return self.result('available')
            # Event revisions may share byte-identical public copy. A positive
            # response alone cannot distinguish this historical revision.
            return self.result('unconfirmed')
        except (OSError, HTTPException, KeyError, ValueError, TypeError):
            return self.result('unconfirmed')
        finally:
            client.close()

    @staticmethod
    def result(status):
        return Response({'status': status, 'checked_at': timezone.now()}, headers={'Cache-Control': 'private, no-store'})
