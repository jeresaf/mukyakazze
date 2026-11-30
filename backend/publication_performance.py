"""Sustained publication concurrency with actual isolated workers and HTTP sessions."""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from time import monotonic, sleep
from uuid import uuid4

from performance_diagnostics import request_evidence, sample_resources
from performance_qualification import BUDGET_MS, DAY, cohort, guard, require, summarize


def seed_publication(clients):
    from django.conf import settings
    from django.contrib.auth import BACKEND_SESSION_KEY, HASH_SESSION_KEY, SESSION_KEY
    from django.contrib.sessions.backends.db import SessionStore

    from accounts.models import User

    # Shared synthetic fixtures go through normal authentication, editorial review,
    # the publication API and an actual renderer. Never install a fixture renderer.
    settings.ALLOWED_HOSTS = [*settings.ALLOWED_HOSTS, 'testserver']
    from test_editorial import occurrences, write
    from test_magazine_compilation import approved
    from test_publication import (REAL_IMAGE, attachment, checked, collection, grant_to, publish)
    from test_render_gateway import binding, credentials

    require(settings.MAGAZINE_SIMULATION and REAL_IMAGE and REAL_IMAGE.startswith('sha256:'),
            'Publication workload needs disposable simulation and a pinned isolated image')
    root = Path(os.environ['PERF_PUBLICATION_SCRATCH'])
    fixture = approved.__wrapped__(occurrences.__wrapped__())
    job, path, edition, publisher = publish(fixture, root, real=True)
    grants = {client.user_id: grant_to(path, publisher, User.objects.get(pk=client.user_id))
              for client in clients[:4]}
    routes = {key: attachment(grant) for key, grant in grants.items()}
    expected = job.artifacts.get(name='magazine.pdf').sha256
    admin = fixture[1]
    session = SessionStore()
    session[SESSION_KEY] = str(admin.pk)
    session[BACKEND_SESSION_KEY] = 'django.contrib.auth.backends.ModelBackend'
    session[HASH_SESSION_KEY] = admin.get_session_auth_hash()
    session['account_version'] = admin.session_version
    session.create()
    fleet = [*clients[:-1], type(clients[0])(admin.pk, session.session_key)]
    fleet[-1].authenticate_session()
    for client in fleet:
        client.diagnostics.clear()
    browser, csrf = credentials(fixture[0])
    request = collection(job.issue_id) + 'renders/'
    jobs = [checked(write(browser, csrf, 'post', request, binding(fixture[3])), 202)['id']
            for _ in range(2)]
    return fleet, routes, expected, jobs, root, REAL_IMAGE, edition['id']


def run_publication_workload(clients, total, report):
    from django.db import connections

    from editorial.models import DistributionEvent, RenderJob
    from editorial.render_worker import process_next
    from events.models import Occurrence

    guard()
    require(total == 50000 and len(clients) == 50, 'Sustained profile must preserve the scale cohort')
    data = report['publication_mixed'] = {'correctness_passed': False, 'waves': 12,
                                         'concurrent_http_sessions': len(clients)}
    fleet, receipts, expected, jobs, root, image, edition = seed_publication(clients)
    data['measurements'] = {}
    outcomes = {key: [] for key in ('listing', 'date_filter', 'report', 'create', 'custody', 'publication_download')}
    started, overlap = monotonic(), 0
    indexes = {client.user_id: index for index, client in enumerate(fleet)}

    def render():
        try:
            return process_next(root, f'publication-perf-{uuid4().hex}', image)
        finally:
            connections.close_all()

    def hit(client):
        index = indexes[client.user_id]
        if index == 49:
            label, status, elapsed, raw = 'custody', *client.request('GET', 'artifact-custody/usage/')
            require(status == 200 and json.loads(raw)['stored_bytes'] > 0, 'Custody usage was unavailable')
        elif client.user_id in receipts:
            label, status, elapsed, raw = 'publication_download', *client.request('GET', receipts[client.user_id])
            require(status == 200 and sha256(raw).hexdigest() == expected, 'Verified edition download failed')
        elif index % 12 == 0:
            label, status, elapsed, raw = 'create', *client.request('POST', 'events/',
                {'title': f'Synthetic publication load {wave:02d} {index:02d}'})
            require(status == 201 and json.loads(raw)['status'] == 'DRAFT', 'Administrative write failed')
        else:
            day = DAY.isoformat()
            specs = [('listing', 'events/'), ('date_filter', f'events/?from={day}&to={day}'),
                     ('report', f'reports/?from={day}&to={day}')]
            label, path = specs[index % len(specs)]
            status, elapsed, raw = client.request('GET', path)
            require(status == 200 and isinstance(json.loads(raw), dict), 'Administrative read failed')
        return label, status, elapsed

    with sample_resources(data.setdefault('diagnostics', {})), ThreadPoolExecutor(max_workers=1) as pool:
        for wave in range(12):
            if wave in (0, 6):
                worker = pool.submit(render)
            overlapping = not worker.done()
            for label, status, elapsed in cohort(fleet, hit):
                outcomes[label].append((status, elapsed))
            overlap += int(overlapping)
            sleep(max(0, started + (wave + 1) * 2 - monotonic()))
            if wave in (5, 11):
                require(str(worker.result(timeout=180)) in jobs, 'Expected candidate worker did not complete')
    data['duration_seconds'] = round(monotonic() - started, 2)
    data['waves_started_while_worker_active'] = overlap
    data['measurements'] = {label: summarize(samples, BUDGET_MS.get(label)) for label, samples in outcomes.items()}
    data['diagnostics']['request_p95'] = request_evidence(fleet)
    data['successful_deliveries'] = DistributionEvent.objects.filter(grant__version_id=edition, action='stream_started').count()
    data['successful_candidates'] = RenderJob.objects.filter(pk__in=jobs, state=RenderJob.State.SUCCEEDED).count()
    require(overlap >= 2 and data['successful_candidates'] == 2, 'Actual worker overlap or completion missing')
    require(data['successful_deliveries'] == len(outcomes['publication_download']) == 48, 'Delivery accounting mismatch')
    require(Occurrence.objects.filter(event__title__startswith='Synthetic publication load ').count() ==
            len(outcomes['create']), 'Administrative write reconciliation mismatch')
    data['correctness_passed'] = True
    data['latency_targets_met'] = all(data['measurements'][key]['budget_met'] for key in outcomes if key in BUDGET_MS)
