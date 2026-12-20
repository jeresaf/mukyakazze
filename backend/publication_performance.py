"""Sustained publication concurrency with actual isolated workers and HTTP sessions."""
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, suppress
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from shutil import copyfile, disk_usage
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import monotonic, sleep
from uuid import uuid4

from performance_diagnostics import report_latency_breakdown, request_evidence, sample_resources, system_counters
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
    return fleet, routes, expected, jobs, root, REAL_IMAGE, edition['id'], fixture, publisher


def sample_renderer_cgroup(container, stopped, samples):
    from isolated_renderer import docker

    try:
        pid = int(docker('inspect', '--format', '{{.State.Pid}}', container))
        relative, = [line.removeprefix('0::').lstrip('/')
                     for line in Path(f'/proc/{pid}/cgroup').read_text().splitlines() if line.startswith('0::')]
        cgroup = Path('/sys/fs/cgroup') / relative
        while not stopped.is_set():
            cpu = dict(line.split() for line in (cgroup / 'cpu.stat').read_text().splitlines())
            sample = {key: int(cpu[key]) for key in ('usage_usec', 'nr_throttled', 'throttled_usec') if key in cpu}
            with suppress(OSError):
                io = (cgroup / 'io.stat').read_text().split()
                sample.update({key: sum(int(word.partition('=')[2]) for word in io if word.startswith(key + '='))
                               for key in ('rbytes', 'wbytes')})
            samples.append(sample)
            stopped.wait(.05)
    except (OSError, ValueError, subprocess.SubprocessError):
        return


def run_publication_workload(clients, total, report, *, server_pids):
    from django.db import connections

    from editorial.models import DistributionEvent, RenderJob
    from editorial.render_worker import process_next
    from events.models import Occurrence
    from isolated_renderer import render_container

    guard()
    require(total == 50000 and len(clients) == 50, 'Sustained profile must preserve the scale cohort')
    data = report['publication_mixed'] = {'correctness_passed': False, 'waves': 12,
                                         'concurrent_http_sessions': len(clients)}
    fleet, receipts, expected, jobs, root, image, edition, fixture, publisher = seed_publication(clients)
    if os.getenv('PERF_R2_LAYOUT') is not None:
        outsider = fleet[4]
        status, _, _ = outsider.request('GET', receipts[fleet[0].user_id])
        data['unauthorized_receipt_status'] = status
        require(status == 404, 'Unentitled requester reached receipt artifact')
        outsider.diagnostics.clear()
    data['measurements'] = {}
    outcomes = {key: [] for key in ('listing', 'date_filter', 'report', 'create', 'custody', 'publication_download')}
    render_arm = os.getenv('PERF_RENDER_ARM', 'scheduled')
    require(render_arm in ('active', 'idle', 'scheduled'), 'Unknown renderer experiment arm')
    require(render_arm == 'scheduled' or os.getenv('PERF_R2_LAYOUT') == 'control',
            'Renderer comparison requires the shared control layout')
    quota = os.getenv('PERF_RENDER_CPUS')
    require(quota is None or (quota in ('1', '2') and render_arm == 'active'), 'Invalid matched renderer quota')
    render_windows, request_windows, block_resources, renderer_usage, phases = [], [], [], [], []
    launched = Event()
    overlap = 0
    indexes = {client.user_id: index for index, client in enumerate(fleet)}

    def render():
        marks = {}

        def launch(*args, **kwargs):
            stopped, samples = Event(), []
            sampler = None
            marks['launcher_enter'] = monotonic()

            def observe(container):
                nonlocal sampler
                marks['docker_started_observed'] = monotonic()
                launched.set()
                if quota:
                    sampler = Thread(target=sample_renderer_cgroup, args=(container, stopped, samples), daemon=True)
                    sampler.start()

            def finished(state):
                marks['docker_exit_observed'] = monotonic()
                render_windows.append(tuple(datetime.fromisoformat(state[key])
                                            for key in ('StartedAt', 'FinishedAt')))

            try:
                return render_container(*args, qualification_observer=observe, qualification_finished=finished,
                                        qualification_cpus=int(quota) if quota else None, **kwargs)
            finally:
                stopped.set()
                if sampler:
                    sampler.join(timeout=2)
                    renderer_usage.append({'samples': len(samples), 'latest': samples[-1] if samples else None})
                marks['launcher_exit'] = monotonic()

        try:
            marks['worker_enter'] = monotonic()
            job = process_next(root, f'publication-perf-{uuid4().hex}', image, launch=launch)
            phases.append({key: round((timestamp - marks['worker_enter']) * 1000, 3)
                           for key, timestamp in {**marks, 'worker_exit': monotonic()}.items()})
            return job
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
        diagnostics = client.diagnostics['writes' if label == 'create' else label]
        timings = {key: diagnostics[key][-1] for key in (
            'wsgi-ms', 'sql-ms', 'worker-queue-ms', 'body-read-ms', 'proxy-admission-ms',
            'thread-before-wsgi-ms', 'directory-lock-acquire-ms', 'directory-lock-hold-ms',
        ) if diagnostics.get(key)}
        return label, status, elapsed, *client.response_window, timings

    with sample_resources(data.setdefault('diagnostics', {})), ThreadPoolExecutor(max_workers=1) as pool:
        started = monotonic()
        for wave in range(12):
            if wave in (0, 6):
                launched.clear()
                worker = pool.submit(render)
                if render_arm == 'idle':
                    require(str(worker.result(timeout=180)) in jobs, 'Idle arm render did not complete')
                elif render_arm == 'active':
                    require(launched.wait(30), 'Active arm renderer did not start')
                if render_arm != 'scheduled':
                    block_resources.append({'first_wave': wave, 'before': system_counters()})
                    block_start = monotonic()
            overlapping = render_arm != 'idle' and not worker.done()
            for label, status, elapsed, request_start, request_end, timings in cohort(fleet, hit):
                outcomes[label].append((status, elapsed))
                request_windows.append((label, status, elapsed, request_start, request_end, timings))
            overlap += int(overlapping)
            deadline = started + (wave + 1) * 2 if render_arm == 'scheduled' else block_start + (wave % 6 + 1) * 2
            sleep(max(0, deadline - monotonic()))
            if wave in (5, 11):
                if render_arm != 'scheduled':
                    block_resources[-1]['after'] = system_counters()
                require(str(worker.result(timeout=180)) in jobs, 'Expected candidate worker did not complete')
    data['duration_seconds'] = round(monotonic() - started, 2)
    data['waves_started_while_worker_active'] = overlap
    populations = {'overlapping': {}, 'outside': {}}
    intervals = []
    for label, status, elapsed, start, end, timings in request_windows:
        seconds = sum(max(0, (min(end, stop) - max(start, begin)).total_seconds())
                      for begin, stop in render_windows)
        populations['overlapping' if seconds else 'outside'].setdefault(label, []).append((status, elapsed))
        intervals.append({'route': label, 'status': status, 'start': start.isoformat(), 'end': end.isoformat(),
                          'wall_ms': round(elapsed, 3), 'overlap_ms': round(seconds * 1000, 3), 'timings': timings})
    data['renderer_overlap'] = {
        'arm': render_arm,
        'cpu_quota': int(quota) if quota else None,
        'last_running_cgroup_samples': renderer_usage,
        'worker_phase_ms_since_entry': phases,
        'containers': [{'start': start.isoformat(), 'end': end.isoformat()} for start, end in render_windows],
        'timed_block_resources': block_resources,
        'requests': intervals,
        **{population: {label: summarize(rows) for label, rows in samples.items()}
           for population, samples in populations.items()},
    }
    data['measurements'] = {label: summarize(samples, BUDGET_MS.get(label)) for label, samples in outcomes.items()}
    data['diagnostics']['request_p95'] = request_evidence(fleet)
    data['diagnostics']['report_latency'] = report_latency_breakdown(fleet, BUDGET_MS['report'])
    data['successful_deliveries'] = DistributionEvent.objects.filter(grant__version_id=edition, action='stream_started').count()
    data['successful_candidates'] = RenderJob.objects.filter(pk__in=jobs, state=RenderJob.State.SUCCEEDED).count()
    require(data['successful_candidates'] == 2 and len(render_windows) == 2, 'Actual renderer completion missing')
    if render_arm == 'idle':
        require(not populations['overlapping'], 'Renderer idle arm overlapped a container')
    else:
        require(overlap >= 2, 'Worker overlap missing')
        if render_arm == 'active':
            require(all(any(max(start, begin) < min(end, stop) for _, _, _, start, end, _ in request_windows)
                        for begin, stop in render_windows), 'Active arm missed a genuine container')
    require(data['successful_deliveries'] == len(outcomes['publication_download']) == 48, 'Delivery accounting mismatch')
    require(Occurrence.objects.filter(event__title__startswith='Synthetic publication load ').count() ==
            len(outcomes['create']), 'Administrative write reconciliation mismatch')
    data['correctness_passed'] = True
    data['latency_targets_met'] = all(data['measurements'][key]['budget_met'] for key in outcomes if key in BUDGET_MS)
    if os.getenv('PERF_PUBLICATION_ENDURANCE') == '1':
        run_endurance(fleet, root, fixture, publisher, report, server_pids=server_pids)


def workload_resources(server_pids, root, wave):
    from django.conf import settings
    from django.db import connection

    children = [child for pid in server_pids
                for child in Path(f'/proc/{pid}/task/{pid}/children').read_text().split()]
    rss, descriptors = [], []
    for pid in children:
        process = Path('/proc') / pid
        with suppress(FileNotFoundError):
            status = process.joinpath('status').read_text().splitlines()
            resident = next((line for line in status if line.startswith('VmRSS:')), None)
            if resident:
                count = sum(1 for _ in process.joinpath('fd').iterdir())
                rss.append(int(resident.split()[1])*1024)
                descriptors.append(count)
    with connection.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM pg_stat_activity WHERE datname=current_database()")
        backends = cursor.fetchone()[0]
    stores = {'custody': Path(settings.RENDER_ARTIFACT_ROOT), 'scratch': root}
    allocated = dict.fromkeys(stores, 0)
    for name, path in stores.items():
        for item in path.rglob('*'):
            with suppress(FileNotFoundError):
                if item.is_file():
                    allocated[name] += item.stat().st_size
    return {'wave': wave, 'database_connections': backends, 'web_workers': len(children),
            'worker_rss_bytes': sorted(rss), 'worker_open_descriptors': sorted(descriptors),
            'filesystem_bytes_in_use': disk_usage(stores['custody']).used,
            'fixture_bytes': allocated}


def run_endurance(fleet, root, fixture, publisher, report, *, server_pids):
    from django.conf import settings
    from django.db import connections

    from accounts.models import User
    from editorial.models import DistributionEvent, PublicationVersion, RenderJob
    from events.models import Occurrence
    from test_publication import RECEIPTS, corrected, grant_to, publish

    from editorial.publication import MAX_FILE_BYTES
    duration = int(os.getenv('PERF_OPS_DURATION', '120'))
    require(duration in (120, 900, 3600), 'Unsupported endurance duration')
    extended = duration > 120
    large_transfers = extended or os.getenv('PERF_R2_LAYOUT') is not None
    backup_experiment = os.getenv('PERF_DR_BACKUP') == '1'
    interval = 5
    waves = duration // interval
    data = report['publication_endurance'] = {'correctness_passed': False, 'waves': waves, 'interval_seconds': interval,
        'concurrent_http_sessions': len(fleet), 'filesystem_before': disk_usage(settings.RENDER_ARTIFACT_ROOT)._asdict(),
        'requested_duration_seconds': duration}
    for client in fleet:
        client.diagnostics.clear()
    samples = {key: [] for key in ('listing', 'date_filter', 'report', 'create', 'custody', 'compile', 'publication_download')}
    # The first four accounts used their rolling rate allowance in the burst.
    # Give the corrected edition to four other members of the same cohort.
    recipients = {client.user_id for client in fleet[4:8]}
    indexes = {client.user_id: i for i, client in enumerate(fleet)}
    routes = {}
    expected_downloads = 0
    exact_cap = []
    checkpoints = []
    backup_trials, restore_trials, wave_times = [], [], []

    def corrected_publication():
        tick = monotonic()
        try:
            approved = corrected(fixture)
            job, path, edition, _ = publish(approved, root, publisher, real=True,
                                            pdf_bytes=MAX_FILE_BYTES if large_transfers else None)
            files = list(job.artifacts.exclude(name='caption.txt').order_by('size').values('name', 'sha256', 'size'))
            receipts = {key: grant_to(path, publisher, User.objects.get(pk=key))['id'] for key in recipients}
            timings = {'deployment_seconds': round(monotonic() - tick, 3),
                       'queue_seconds': (job.started_at - job.created_at).total_seconds(),
                       'render_and_registration_seconds': (job.finished_at - job.started_at).total_seconds()}
            return receipts, files, edition, approved[3], timings
        finally:
            connections.close_all()

    def operation(client):
        index = indexes[client.user_id]
        if extended and index == 49 and wave % 12 == 0:
            label = 'workbook_export'
            day = DAY.isoformat()
            status, elapsed, raw = client.request('GET', f'events/workbook/export/?from={day}&to={day}')
            require(status == 200 and raw.startswith(b'PK'), 'Workbook HTTP export failed')
        elif index == 49:
            label = 'custody'
            status, elapsed, raw = client.request('GET', 'artifact-custody/usage/')
            require(status == 200 and json.loads(raw)['stored_bytes'] > 0, 'Custody inspection failed')
        elif index == 47 and routes:
            label = 'compile'
            status, elapsed, raw = client.request('POST', f'issues/{edition["issue_id"]}/compile/', {
                'expected_version': editorial['version'], 'fingerprint': editorial['fingerprint'],
                'decision_id': editorial['decision_id'], 'format': 'snapshot'})
            require(status == 200 and json.loads(raw)['snapshot']['issue']['version'] == edition['issue_version'],
                    'Compilation returned the wrong revision')
        elif client.user_id in routes and wave % 2 == 0:
            label = 'publication_download'
            maximum = large_transfers and index == 4 and wave % 6 == 0
            record = files[-1 if (maximum or not large_transfers and wave % 4) else 0]
            url = f'{RECEIPTS}{routes[client.user_id]}/artifacts/{record["name"]}/'
            status, elapsed, raw = client.request('GET', url)
            require(status == 200, f'Endurance download returned HTTP {status}')
            require(len(raw) == record['size'] and sha256(raw).hexdigest() == record['sha256'],
                    'Endurance download integrity failure')
            if maximum:
                require(len(raw) == MAX_FILE_BYTES, 'Maximum transfer fixture returned a short file')
                exact_cap.append((status, elapsed))
        elif index % 12 == 0:
            label = 'create'
            status, elapsed, raw = client.request('POST', 'events/',
                {'title': f'Synthetic publication endurance {wave:02d} {index:02d}'})
            require(status == 201 and json.loads(raw)['version'] == 1, 'Endurance write failed')
        else:
            day = DAY.isoformat()
            label, path = [('listing', 'events/'), ('date_filter', f'events/?from={day}&to={day}'),
                           ('report', f'reports/?from={day}&to={day}')][index % 3]
            status, elapsed, raw = client.request('GET', path)
            require(status == 200 and isinstance(json.loads(raw), dict), 'Endurance administrative read failed')
        return label, status, elapsed

    with ExitStack() as stack:
        if backup_experiment:
            from editorial.custody_backup import pack

            stage = Path(stack.enter_context(TemporaryDirectory(dir=root.parent, prefix='recovery-overlap-')))
            archive = stage / 'original.tar'
            invalid = stage / 'malformed.tar'
            pack(archive)
            invalid.touch(mode=0o600, exist_ok=False)
            copyfile(archive, invalid)
            with invalid.open('ab') as output:
                output.write(b'synthetic data beyond archive padding')
        stack.enter_context(sample_resources(data.setdefault('diagnostics', {})))
        pool = stack.enter_context(ThreadPoolExecutor(max_workers=2 if backup_experiment else 1))
        if extended:
            samples['workbook_export'] = []
        started = monotonic()
        future = pool.submit(corrected_publication)
        for wave in range(waves):
            if backup_experiment and wave in (4, 16):
                backup_trials.append(pool.submit(coordinated_probe, root, wave == 16))
            if backup_experiment and wave in (0, 12):
                restore_trials.append(pool.submit(restore_probe, stage, invalid if wave else archive, wave == 12))
            if not routes and (future.done() or wave == waves // 2):
                routes, files, edition, editorial, timings = future.result(timeout=180)
            if routes and wave % 2 == 0:
                expected_downloads += len(routes)
            wave_start = monotonic()
            observed = cohort(fleet, operation)
            if backup_experiment:
                wave_times.append((wave_start, monotonic(), observed))
            for label, status, elapsed in observed:
                samples[label].append((status, elapsed))
            data['waves_completed'] = wave + 1
            if large_transfers and (wave in (waves-1, waves//4, waves//2, 3*waves//4) or wave == 1):
                checkpoints.append(workload_resources(server_pids, root, wave+1))
            sleep(max(0, started + (wave + 1) * interval - monotonic()))
    data['duration_seconds'] = round(monotonic() - started, 2)
    data['measurements'] = {name: summarize(rows, BUDGET_MS.get(name)) for name, rows in samples.items()}
    data['diagnostics']['request_p95'] = request_evidence(fleet)
    data['diagnostics']['report_latency'] = report_latency_breakdown(fleet, BUDGET_MS['report'])
    data['filesystem_after'] = disk_usage(settings.RENDER_ARTIFACT_ROOT)._asdict()
    data['throughput_per_second'] = round(sum(map(len, samples.values())) / data['duration_seconds'], 2)
    data['edition_lifecycle'] = timings
    data['download_bytes_smallest_and_largest'] = [files[0]['size'], files[-1]['size']]
    data['download_count'] = len(samples['publication_download'])
    data['write_count'] = len(samples['create'])
    if large_transfers:
        data['maximum_transfer'] = summarize(exact_cap)
        data['maximum_transfer']['verified_bytes'] = len(exact_cap) * MAX_FILE_BYTES
        data['resource_checkpoints'] = checkpoints
        require(len(exact_cap) >= duration // 60, 'Insufficient maximum-size verified transfers')
    if duration == 3600:
        require((data['write_count'], data['download_count'], len(exact_cap)) == (3600, 1436, 119),
                'Hour-long qualification request populations changed')
    if backup_experiment:
        captures = [trial.result() for trial in backup_trials]
        restores = [trial.result() for trial in restore_trials]
        windows = {label: {} for label in ('capture', 'restore', 'ordinary')}
        for start, end, entries in wave_times:
            active = [label for label, trials in (('capture', captures), ('restore', restores))
                      if any(trial['start'] <= end and trial['end'] >= start for trial in trials)]
            require(len(active) < 2, 'Capture and restore traffic overlap in the comparison')
            label = active[0] if active else 'ordinary'
            for route, status, elapsed in entries:
                windows[label].setdefault(route, []).append((status, elapsed))
        require(all(windows.values()), 'Missing comparison with active coordinated capture or restore')
        require(all(any(trial['start'] <= end and trial['end'] >= start for start, end, _ in wave_times)
                    for trial in captures + restores), 'Recovery trial missed all active traffic waves')
        data['backup_overlap'] = {label: {route: summarize(rows) for route, rows in entries.items()}
                                  for label, entries in windows.items()}
        data['backup_captures'] = [{'seconds': round(c['end'] - c['start'], 3), 'interrupted': c['interrupted']}
                                   for c in captures]
        data['backup_restores'] = [dict(seconds=round(r['end'] - r['start'], 3), rejected=r['rejected'],
                                        restored_versions=r['versions']) for r in restores]
    require(sum(map(len, samples.values())) == waves * len(fleet), 'Endurance request count mismatch')
    require(DistributionEvent.objects.filter(grant__version_id=edition['id'], action='stream_started').count() ==
            data['download_count'] == expected_downloads, 'Endurance delivery ledger mismatch')
    from accounts.models import AuditEvent
    written = Occurrence.objects.filter(event__title__startswith='Synthetic publication endurance ')
    require(written.count() == written.order_by().values('event__title').distinct().count() == data['write_count'] ==
            AuditEvent.objects.filter(action='event_created', target_id__in=written.values('pk')).count(),
            'Endurance database write ledger mismatch')
    version = PublicationVersion.objects.get(pk=edition['id'])
    require(version.decisions.filter(action='authorize').count() == version.decisions.filter(action='release').count() == 1
            and version.supersedes.state == PublicationVersion.State.SUPERSEDED
            and version.custody.job.state == RenderJob.State.SUCCEEDED, 'Endurance edition lifecycle mismatch')
    data['correctness_passed'] = True
    data['latency_targets_met'] = all(data['measurements'][name]['budget_met'] for name in samples if name in BUDGET_MS)


def coordinated_probe(root, interrupted):
    from django.db import connections
    from editorial.custody_backup import dump_database, pack

    guard()
    started = monotonic()

    def faulty_dump(snapshot, destination):
        dump_database(snapshot, destination)
        raise InterruptedError('Deliberate synthetic interruption')

    try:
        with TemporaryDirectory(dir=root.parent, prefix='backup-overlap-') as directory:
            output = Path(directory) / 'protected.tar'
            try:
                pack(output, dump=faulty_dump if interrupted else dump_database)
                require(not interrupted and output.is_file(), 'Unexpected backup output')
            except InterruptedError:
                require(interrupted and not output.exists(), 'Interrupted backup published a result')
    finally:
        connections.close_all()
    return {'start': started, 'end': monotonic(), 'interrupted': interrupted}


def restore_probe(stage, archive, rejected):
    from django.db import connection, connections
    from psycopg import sql

    from editorial.render_storage import RESTORE_MARKER

    guard()
    database = 'muk_custody_restore_overlap_' + uuid4().hex[:12]
    target = stage / database
    target.mkdir(mode=0o700)
    with connection.cursor() as cursor:
        cursor.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(database)))
    started = monotonic()
    try:
        env = {**os.environ, 'POSTGRES_DB': database, 'MUK_CUSTODY_RESTORE': 'isolated',
               'MUK_RENDER_ARTIFACT_ROOT': str(target), 'MUK_RESTORE_STAGING': str(stage)}
        restored = subprocess.run([sys.executable, 'manage.py', 'artifact_custody', 'restore', str(archive)],
                                  env=env, capture_output=True, text=True, timeout=90)
        marker = (target / RESTORE_MARKER).is_file()
        if rejected:
            require(restored.returncode != 0 and marker and 'Custody operation refused' in restored.stderr,
                    'Malformed restore did not fail closed after staging')
            isolated = connection.copy(alias='rejected_overlap_restore')
            isolated.settings_dict['NAME'] = database
            try:
                require(not isolated.introspection.table_names(), 'Malformed restore populated the isolated database')
            finally:
                isolated.close()
            versions = 0
        else:
            require(restored.returncode == 0 and not marker, 'Isolated overlap restore did not activate')
            versions = json.loads(restored.stdout)['versions']
            require(versions > 0, 'Isolated overlap restore lacked custody history')
        return {'start': started, 'end': monotonic(), 'rejected': rejected, 'versions': versions}
    finally:
        try:
            with connection.cursor() as cursor:
                cursor.execute(sql.SQL('DROP DATABASE {}').format(sql.Identifier(database)))
        finally:
            connections.close_all()
