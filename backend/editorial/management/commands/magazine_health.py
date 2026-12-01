"""Read-only operational probe. Exposed through the local management CLI only."""
import json
from datetime import timedelta
import os

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError
from django.db.models import Count, F, Min, Q
from django.utils import timezone

from config.magazine_operations import read_only_mount, web_docker_unavailable
from editorial.custody import reconcile
from editorial.models import RenderJob
from editorial.render_storage import CHUNK, MAX_OUTPUT, PosixCustody
from editorial.render_worker import RECOVERY_AGE


def age_seconds(start, now):
    return max(0, int((now - start).total_seconds())) if start else 0


def queue_snapshot(now):
    state = RenderJob.State
    active = RenderJob.objects.filter(state__in=(state.QUEUED, state.RUNNING)).aggregate(
        queued=Count('pk', filter=Q(state=state.QUEUED)),
        running=Count('pk', filter=Q(state=state.RUNNING)),
        oldest_queued=Min('created_at', filter=Q(state=state.QUEUED)),
        oldest_running=Min('started_at', filter=Q(state=state.RUNNING)),
        stale_attempts=Count('pk', filter=Q(state=state.RUNNING, started_at__lte=now - RECOVERY_AGE)),
    )
    active['oldest_queued_seconds'] = age_seconds(active.pop('oldest_queued'), now)
    active['oldest_running_seconds'] = age_seconds(active.pop('oldest_running'), now)
    active['failed_last_hour'] = RenderJob.objects.filter(state=state.FAILED, finished_at__gte=now - timedelta(hours=1)).count()
    completed = RenderJob.objects.filter(state=state.SUCCEEDED, finished_at__gte=now - timedelta(hours=1))
    active['completed_last_hour'] = completed.count()
    times = sorted(delta.total_seconds() for delta in completed.order_by('-finished_at').values_list(
        F('finished_at')-F('started_at'), flat=True)[:512])
    active['completion_p95_seconds'] = times[(len(times)*95+99)//100-1] if times else 0
    active['queue_limit'] = settings.RENDER_QUEUE_LIMIT
    return active


def snapshot(*, inventory, queue_age_seconds):
    mode = getattr(settings, 'MAGAZINE_OPERATIONS', 'preview' if settings.RENDER_ARTIFACT_ROOT else 'disabled')
    component = getattr(settings, 'MAGAZINE_COMPONENT', 'development')
    result = {'status': 'disabled', 'mode': mode, 'component': component, 'problems': []}
    problems = result['problems']
    if component == 'web' and not web_docker_unavailable():
        problems.append('web_docker_access')
    if mode == 'preview':
        try:
            if component in ('web', 'backup') and not read_only_mount(settings.RENDER_ARTIFACT_ROOT):
                problems.append('custody_mount_not_read_only')
            storage = PosixCustody()
            storage.assert_ready()
            stats = os.statvfs(storage.root)
            free = stats.f_bavail * stats.f_frsize
            custody = result['custody'] = {'free_bytes': free, 'filesystem_bytes': stats.f_blocks * stats.f_frsize,
                                           'limit_bytes': settings.CUSTODY_CAPACITY_BYTES}
            if free < MAX_OUTPUT + CHUNK:
                problems.append('custody_disk_headroom_low')
            if inventory:
                measured = reconcile()
                custody.update(stored_bytes=measured['stored_bytes'], missing_count=len(measured['missing']),
                               orphan_count=len(measured['orphans']))
                if custody['missing_count'] or custody['orphan_count']:
                    problems.append('custody_inventory_mismatch')
                if custody['limit_bytes'] - custody['stored_bytes'] < MAX_OUTPUT:
                    problems.append('custody_quota_headroom_low')
        except (OSError, ValueError):
            problems.append('custody_unavailable')
        except DatabaseError:
            problems.append('custody_inventory_database_unavailable')
        try:
            jobs = result['queue'] = queue_snapshot(timezone.now())
            if jobs['stale_attempts']:
                problems.append('stale_render_attempts')
            if jobs['oldest_queued_seconds'] >= queue_age_seconds:
                problems.append('render_queue_delayed')
            if jobs['queued'] + jobs['running'] >= jobs['queue_limit']:
                problems.append('render_queue_full')
        except DatabaseError:
            problems.append('render_queue_unavailable')
        result['status'] = 'ok'
    if problems:
        result['status'] = 'degraded'
    return result


class Command(BaseCommand):
    help = 'Report local magazine operations health without exposing identifiers, paths or secrets.'

    def add_arguments(self, parser):
        parser.add_argument('--inventory', action='store_true', help='Include the bounded read-only custody reconciliation.')
        parser.add_argument('--queue-age-seconds', type=int, default=300)

    def handle(self, *, inventory, queue_age_seconds, **options):
        if not 1 <= queue_age_seconds <= 86400:
            raise CommandError('Queue age threshold must be between 1 and 86400 seconds.')
        result = snapshot(inventory=inventory, queue_age_seconds=queue_age_seconds)
        self.stdout.write(json.dumps(result, sort_keys=True))
        if result['status'] == 'degraded':
            raise CommandError('Magazine operations are degraded.')
