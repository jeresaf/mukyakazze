"""Disposable PostgreSQL + real HTTP workload. Run only on the dedicated CI database."""
import json
import math
import os
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from dataclasses import asdict
from datetime import UTC, date, datetime, timedelta, time as clock
from http.client import HTTPConnection, HTTPException
from http.cookies import SimpleCookie
from io import BytesIO
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

from performance_diagnostics import client_release, occupancy_evidence, record_request, request_evidence, sample_resources
from performance_executor import executor_evidence
from performance_topology import PRIMARY_PORT, Pool, configured_layout, fixture_port

PROFILES = {'smoke': (5000, 10, 3), 'scale': (50000, 50, 2), 'capacity': (50000, 100, 1)}
DAY = date(2027, 1, 1)
IMPORT_DAY = date(2028, 1, 1)
BASE = '/api/v1/admin/'
HOST, PORT = '127.0.0.1', PRIMARY_PORT
SERVER_CONFIGS = {'4x8': (4, 8), '4x4': (4, 4), '8x2': (8, 2), '4x2': (4, 2)}
BUDGET_MS = {'statistics': 500, 'listing': 500, 'search': 500,
             'date_filter': 500, 'report': 500, 'create': 1000}


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def server_config():
    name = os.getenv('PERF_SERVER_CONFIG', '4x8')
    require(name in SERVER_CONFIGS, 'Invalid WSGI server configuration')
    return name, *SERVER_CONFIGS[name]


def gin_mode():
    mode = os.getenv('PERF_GIN_FASTUPDATE', 'on')
    require(mode in ('on', 'off'), 'Invalid GIN fastupdate experiment mode')
    return mode


def gin_snapshot():
    """Only aggregate index maintenance metrics from the disposable database."""
    guard()
    from django.db import connection
    with connection.cursor() as cursor:
        cursor.execute('SELECT current_database()')
        require(cursor.fetchone()[0] == 'muk_perf_ci', 'Wrong index diagnostic database')
        cursor.execute("""SELECT c.reloptions, pg_relation_size(c.oid),
                                 g.pending_pages, g.pending_tuples
                          FROM pg_class c
                          CROSS JOIN LATERAL pgstatginindex(c.oid::regclass) g
                          WHERE c.oid = 'public.events_title_trgm_idx'::regclass""")
        options, size, pages, tuples = cursor.fetchone()
    return {'reloptions': options or [], 'index_bytes': size,
            'pending_pages': pages, 'pending_tuples': tuples}


def guard():
    require(os.getenv('GITHUB_ACTIONS') == 'true' and
            os.getenv('PERF_DISPOSABLE_DATABASE') == 'muk_perf_ci' and
            os.getenv('POSTGRES_DB') == 'muk_perf_ci' and
            os.getenv('POSTGRES_HOST') == HOST and
            os.getenv('DJANGO_DEBUG') == '1',
            'Refusing workload outside dedicated disposable CI database')


def summarize(samples, budget=None):
    values = sorted(ms for _, ms in samples)
    require(bool(values), 'No measurements collected')
    pct = lambda p: round(values[math.ceil(p * len(values)) - 1], 2)
    p95 = pct(.95)
    return {'requests': len(values), 'statuses': dict(Counter(str(s) for s, _ in samples)),
            'p50_ms': pct(.5), 'p95_ms': p95, 'p99_ms': pct(.99),
            'max_ms': round(values[-1], 2), 'budget_p95_ms': budget,
            'budget_met': None if budget is None else p95 < budget}


class BrowserlessClient:
    def __init__(self, user_id, session_key):
        self.user_id = str(user_id)
        self.cookies = {'sessionid': session_key}
        self.csrf = None
        self.https = None
        self.https_last_use = 0.0
        self.response_window = None
        self.layout = configured_layout()
        self.diagnostics = defaultdict(lambda: defaultdict(list))

    def request(self, method, path, payload=None, multipart=None):
        headers = {'Accept': 'application/json',
                   'Cookie': '; '.join(f'{k}={v}' for k, v in self.cookies.items())}
        if self.csrf:
            headers['X-CSRFToken'] = self.csrf
        body = None
        if multipart is not None:
            boundary = uuid4().hex
            segments = []
            for key, value in multipart[0].items():
                segments += [f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode()]
            segments += [f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="synthetic.xlsx"\r\nContent-Type: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet\r\n\r\n'.encode(), multipart[1], f'\r\n--{boundary}--\r\n'.encode()]
            body = b''.join(segments)
            headers['Content-Type'] = 'multipart/form-data; boundary=' + boundary
        elif payload is not None:
            body = json.dumps(payload).encode()
            headers['Content-Type'] = 'application/json'
        acquisition_start = time.perf_counter()
        proxy_port = os.getenv('PERF_HTTPS_PORT')
        if proxy_port:
            from performance_https import client_connection

            if self.https is None:
                self.https = client_connection(int(proxy_port), os.environ['PERF_HTTPS_CERT'])
            elif time.perf_counter() - self.https_last_use >= 20:
                self.https.close()
            connection = self.https
            headers['Referer'] = f'https://{HOST}:{proxy_port}/'
            # Match Django's secure CSRF origin to the forwarded host.
            headers['Origin'] = f'https://{HOST}'
        else:
            connection = HTTPConnection(HOST, fixture_port(self.layout, method, path), timeout=180)
        wall_start = datetime.now(UTC)
        started = time.perf_counter()
        released = client_release.get()
        try:
            reused = connection.sock is not None
            if not reused:
                connection.connect()
            send_start = time.perf_counter()
            tcp_connect_ms = (send_start - started) * 1000 if not reused else 0.0
            connection.request(method, path if path.startswith('/api/v1/magazine-receipts/') else BASE + path,
                               body=body, headers=headers)
            request_send_ms = (time.perf_counter() - send_start) * 1000
            response = connection.getresponse()
            first_byte = (time.perf_counter() - started) * 1000
            content = response.read()
            elapsed = (time.perf_counter() - started) * 1000
            self.response_window = (wall_start, wall_start + timedelta(milliseconds=elapsed))
            record_request(self.diagnostics, method, path, elapsed, response, first_byte=first_byte,
                           tcp_connect_ms=tcp_connect_ms, connection_reused=reused, request_send_ms=request_send_ms,
                           acquisition_ms=(started-acquisition_start)*1000,
                           launch_ms=(acquisition_start-released)*1000 if released is not None else None)
            for name, value in response.getheaders():
                if name.lower() == 'set-cookie':
                    cookie = SimpleCookie(); cookie.load(value)
                    for key, morsel in cookie.items():
                        self.cookies[key] = morsel.value
            require('no-store' in response.getheader('Cache-Control', ''), 'Missing admin cache protection')
            return response.status, elapsed, content
        except BaseException:
            connection.close()
            raise
        finally:
            if not proxy_port:
                connection.close()
            else:
                self.https_last_use = time.perf_counter()

    def authenticate_session(self):
        status, _, raw = self.request('GET', 'auth/session/')
        require(status == 200, 'Session probe failed')
        data = json.loads(raw)
        require(data.get('user') and data['user']['id'] == self.user_id, 'Session identity mismatch')
        require('csrftoken' in self.cookies, 'CSRF cookie absent')
        self.csrf = data['csrf_token']


def seed(total, workers, report):
    from django.conf import settings
    from django.contrib.auth import SESSION_KEY, BACKEND_SESSION_KEY, HASH_SESSION_KEY
    from django.contrib.auth.models import Group
    from django.contrib.sessions.backends.db import SessionStore
    from django.db import connection, transaction
    from accounts.models import User, AuditEvent
    from accounts.services import provision_roles
    from catalog.models import Category, Country, City, Area, Venue, Promoter
    from events.models import Event, Occurrence, Price, Verification
    from editorial.models import Issue

    require(settings.DATABASES['default']['NAME'] == 'muk_perf_ci' and settings.DEBUG,
            'Django settings do not match disposable workload')
    with connection.cursor() as cursor:
        cursor.execute('SELECT current_database()')
        require(cursor.fetchone()[0] == 'muk_perf_ci', 'Wrong PostgreSQL database')
    require(not any(m.objects.exists() for m in (User, Event, Occurrence, AuditEvent, Verification, Issue)),
            'Workload requires fresh database; no existing records will be replaced')
    # Compare the physical index setting before any synthetic inserts. This is
    # qualification-only DDL, not a change to application migrations.
    mode = gin_mode()
    with connection.cursor() as cursor:
        cursor.execute('CREATE EXTENSION IF NOT EXISTS pgstattuple')
        cursor.execute('ALTER INDEX public.events_title_trgm_idx SET (fastupdate = ' + mode + ')')
    report['gin_index'] = {'mode': mode, 'before_seed': gin_snapshot()}
    seed_started = time.perf_counter()
    provision_roles()
    category = Category.objects.get(code='MUSIC')
    with transaction.atomic():
        country = Country.objects.create(name='Synthetic performance country')
        city = City.objects.create(name='Synthetic performance city', country=country)
        area = Area.objects.create(name='Synthetic performance area', city=city)
        venue = Venue.objects.create(name='Synthetic performance venue', area=area)
        promoter = Promoter.objects.create(name='Synthetic performance promoter')
        users = [User(email=f'perf-{i}@example.test', display_name=f'Synthetic editor {i}') for i in range(workers)]
        for user in users:
            user.set_unusable_password()
        User.objects.bulk_create(users)
        group = Group.objects.get(name='Editor')
        User.groups.through.objects.bulk_create([User.groups.through(user_id=u.pk, group_id=group.pk) for u in users])
        for first in range(0, total, 1000):
            indexes = range(first, min(first+1000, total))
            events = [Event(title=f'Performance seed {i:06d}', category=category, promoter=promoter,
                            created_by=users[i % workers]) for i in indexes]
            Event.objects.bulk_create(events, batch_size=1000)
            rows = []
            for i, event in zip(indexes, events):
                day = DAY + timedelta(days=i % 100)
                rows.append(Occurrence(event=event, venue=venue, editorial_date=day,
                                       starts_at=datetime.combine(day, clock(18), ZoneInfo('Africa/Kampala')),
                                       source='Synthetic performance fixture'))
            Occurrence.objects.bulk_create(rows, batch_size=1000)
            Price.objects.bulk_create([Price(occurrence=row) for row in rows], batch_size=1000)
    with connection.cursor() as cursor:
        cursor.execute('ANALYZE')
    report['gin_index']['after_seed'] = gin_snapshot()
    report['gin_index']['seed_seconds'] = round(time.perf_counter()-seed_started, 3)
    clients = []
    # Explicitly exclude login throughput from this profile: seed independent sessions
    # rather than disabling the real rate limiter or sharing a superuser credential.
    for user in users:
        session = SessionStore()
        session[SESSION_KEY] = str(user.pk)
        session[BACKEND_SESSION_KEY] = 'django.contrib.auth.backends.ModelBackend'
        session[HASH_SESSION_KEY] = user.get_session_auth_hash()
        session['account_version'] = user.session_version
        session.create()
        clients.append(BrowserlessClient(user.pk, session.session_key))
    return clients, category, venue, promoter


def cohort(clients, operation, rounds=1):
    samples = []
    for _ in range(rounds):
        released = None
        def release():
            nonlocal released
            released = time.perf_counter()
        barrier = threading.Barrier(len(clients), timeout=30, action=release)
        def run(client):
            barrier.wait()
            token = client_release.set(released)
            try:
                return operation(client)
            finally:
                client_release.reset(token)
        with ThreadPoolExecutor(max_workers=len(clients)) as pool:
            samples.extend(pool.map(run, clients))
    return samples


def expect_json(client, method, path, expected, payload=None, multipart=None):
    status, elapsed, raw = client.request(method, path, payload, multipart)
    require(status == expected, f'{method} {path.split("?")[0]}: expected {expected}, received {status}')
    return (status, elapsed), json.loads(raw)


def make_workbook(category, venue, promoter, size):
    from openpyxl import Workbook
    from events.workbooks import HEADERS
    book = Workbook(); sheet = book.active; sheet.title = 'Events'; sheet.append(HEADERS)
    for i in range(size):
        row = [None] * len(HEADERS)
        row[1:9] = [f'Synthetic import {i:04d}', category.label, IMPORT_DAY, clock(18),
                    clock(20), venue.name, venue.area.name, None]
        row[11] = promoter.name
        row[14] = 'Draft'
        sheet.append(row)
    buf = BytesIO(); book.save(buf); book.close(); return buf.getvalue()


def summarize_plan(value):
    """Retain execution metrics and node types, never predicates or SQL text."""
    if isinstance(value, str):
        value = json.loads(value)
    root = value[0]
    fields = ('Node Type', 'Index Name', 'Relation Name', 'Plan Rows',
              'Actual Rows', 'Actual Loops', 'Actual Total Time',
              'Shared Hit Blocks', 'Shared Read Blocks')

    def node(plan):
        result = {key: plan[key] for key in fields if key in plan}
        if plan.get('Plans'):
            result['children'] = [node(child) for child in plan['Plans']]
        return result

    return {'planning_ms': root.get('Planning Time'),
            'execution_ms': root.get('Execution Time'), 'plan': node(root['Plan'])}


def compare_report_date_plans(day):
    """Pair both outer predicates against one disposable PostgreSQL snapshot."""
    from django.db import connection, transaction
    from django.db.models import Count
    from events.models import Occurrence
    from events.reports import REPORT_DIMENSIONS

    cohort = Occurrence.objects.filter(editorial_date__range=(day, day))
    ids = cohort.order_by('pk').values('pk')[:5001]
    queries = {
        label: queryset.filter(pk__in=ids).order_by()
        .values_list(*REPORT_DIMENSIONS).annotate(occurrence_count=Count('pk'))
        for label, queryset in (('indexed_outer_date', cohort), ('outer_id_only', Occurrence.objects.all()))
    }
    order = ('indexed_outer_date', 'outer_id_only', 'outer_id_only', 'indexed_outer_date')
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        require(Counter(queries['indexed_outer_date']) == Counter(queries['outer_id_only']),
                'Report predicate comparison changed grouped counts')
        return [{'arm': arm, **summarize_plan(queries[arm].explain(analyze=True, buffers=True, format='json'))}
                for arm in order]


def run_workload(clients, category, venue, promoter, total, rounds, report):
    from django.test import Client
    from django.test.utils import CaptureQueriesContext
    from django.db import connection
    from openpyxl import load_workbook
    from accounts.models import AuditEvent
    from events.models import Occurrence, Verification

    for client in clients:
        client.authenticate_session()
    measures = report['measurements']
    day = DAY.isoformat()
    queries = {'statistics': ('events/statistics/', 'active', total),
               'listing': ('events/', 'count', total),
               'search': ('events/?search=Performance%20seed%20000001', 'count', 1),
               'date_filter': (f'events/?from={day}&to={day}', 'count', total//100),
               'report': (f'reports/?from={day}&to={day}', 'active', total//100)}
    for name, (path, key, count) in queries.items():
        # Separate in-process query count probe, never included in HTTP timing.
        probe = Client(HTTP_HOST=HOST)
        probe.cookies['sessionid'] = clients[0].cookies['sessionid']
        probe_start = time.perf_counter()
        statements = []

        def capture(execute, sql, params, many, context):
            # Capture synthetic list, candidate discovery and report SELECTs.
            # EXPLAIN is run outside the timed probe and outside the HTTP cohort.
            if (name in ('listing', 'search', 'date_filter', 'report') and not many
                    and sql.lstrip().upper().startswith('SELECT ')
                    and ('"events_occurrence"' in sql or '"events_verification"' in sql
                         or (name == 'search' and ('FROM "events_event"' in sql or 'FROM "catalog_venue"' in sql)))
                    and 'FOR UPDATE' not in sql.upper()):
                statements.append((sql, params))
            return execute(sql, params, many, context)

        with connection.execute_wrapper(capture), CaptureQueriesContext(connection) as ctx:
            response = probe.get(BASE+path)
        probe_elapsed = (time.perf_counter() - probe_start) * 1000
        require(response.status_code == 200 and response.json()[key] == count, f'Query probe {name} mismatch')
        report['query_counts'][name] = len(ctx)
        sql_times = [float(q['time']) * 1000 for q in ctx.captured_queries]
        report.setdefault('query_probe_timings', {})[name] = {
            'wall_ms': round(probe_elapsed, 2), 'sql_ms_approx': round(sum(sql_times), 2),
            'longest_sql_ms_approx': max(sql_times, default=0),
        }
        # Do not retain SQL text, session identifiers or parameters. Plans are
        # collected after the cohort so diagnostic work cannot warm its queries.
        def read(client):
            sample, data = expect_json(client, 'GET', path, 200)
            require(data[key] == count, f'{name} count mismatch')
            if key == 'count':
                require(len(data['results']) == min(25, count), f'{name} pagination mismatch')
                require(len({x['id'] for x in data['results']}) == len(data['results']), f'{name} duplicate results')
            return sample
        # A warm-up on a valid session, excluded from latency samples.
        read(clients[0])
        measures[name] = summarize(cohort(clients, read, rounds), BUDGET_MS[name])
        print(name, measures[name], flush=True)
        if statements:
            plans = []
            with connection.cursor() as cursor:
                for sql, params in statements:
                    cursor.execute('EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) ' + sql, params)
                    plans.append(summarize_plan(cursor.fetchone()[0]))
            report.setdefault('query_execution_plans', {})[name] = plans

    # Export exactly 5,000 seeded occurrences at both dataset scales.
    days = 5000 // (total//100)
    end = DAY + timedelta(days=days-1)
    path = f'events/workbook/export/?from={day}&to={end.isoformat()}'
    status, ms, raw = clients[0].request('GET', path)
    require(status == 200, f'5000-row export status {status}')
    wb = load_workbook(BytesIO(raw), read_only=True)
    try:
        require(sum(1 for _ in wb['Event report'].values) == 5001, 'Wrong export event count')
        require(sum(1 for _ in wb['Ticket prices'].values) == 5001, 'Wrong export price count')
    finally:
        wb.close()
    measures['export_5000'] = summarize([(status, ms)])

    def create(client):
        started = time.perf_counter()
        try:
            status, elapsed, raw = client.request('POST', 'events/',
                                  {'title': f'Synthetic concurrent create {client.user_id}'})
        except (OSError, HTTPException) as exc:
            # A lost response may hide a committed write. Never retry it blindly.
            return type(exc).__name__, (time.perf_counter()-started)*1000
        if status == 201:
            data = json.loads(raw)
            require(data['status'] == 'DRAFT' and data['version'] == 1, 'Created event state mismatch')
        return status, elapsed
    outcomes = cohort(clients, create)
    measures['create'] = summarize(outcomes, BUDGET_MS['create'])
    created = list(Occurrence.objects.filter(event__title__startswith='Synthetic concurrent create ').values_list('pk', flat=True))
    audit_count = AuditEvent.objects.filter(action='event_created', target_id__in=created).count()
    report['create_reconciliation'] = {'attempted': len(clients), 'committed': len(created),
                                       'audit_rows': audit_count,
                                       'unique_titles': Occurrence.objects.filter(pk__in=created).order_by().values('event__title').distinct().count()}
    require(all(status == 201 for status, _ in outcomes), 'Concurrent create response failure; see reconciliation')
    require(len(created) == audit_count == report['create_reconciliation']['unique_titles'] == len(clients), 'Missing or duplicate create/audit rows')
    # Now every profile has >5,000 occurrences: unbounded export must fail.
    status, ms, _ = clients[0].request('GET', 'events/workbook/export/')
    require(status == 400, 'Oversized export was not rejected')
    measures['export_over_limit'] = summarize([(status, ms)])

    _, draft = expect_json(clients[0], 'POST', 'events/', 201, {'title':'Synthetic edit race'})
    target = f"events/{draft['id']}/"
    def edit(client):
        status, elapsed, _ = client.request('PATCH', target, {'expected_version':1, 'notes':f'Edit {client.user_id}'})
        return status, elapsed
    results = cohort(clients[:2], edit)
    require(sorted(s for s,_ in results) == [200,409], 'Edit race did not yield one success and one stale conflict')
    row = Occurrence.objects.get(pk=draft['id'])
    require(row.version == 2 and row.notes in {f'Edit {c.user_id}' for c in clients[:2]}, 'Edit race final state invalid')
    require(AuditEvent.objects.filter(action='event_updated', target_id=row.pk).count() == 1, 'Edit race audit mismatch')
    measures['edit_race'] = summarize(results)

    _, candidate = expect_json(clients[0], 'POST', 'events/', 201, {
        'title':'Synthetic verification race', 'category_id':str(category.pk),
        'venue_id':str(venue.pk), 'editorial_date':day,
        'starts_at':day+'T19:00:00+03:00', 'source':'Synthetic confirmation'})
    target = f"events/{candidate['id']}/actions/"
    _, submitted = expect_json(clients[0], 'POST', target, 200, {'action':'submit','expected_version':1})
    _, reviewed = expect_json(clients[1], 'POST', target, 200, {'action':'review','expected_version':submitted['version'],'reason':'Synthetic review'})
    def verify(client):
        status, elapsed, _ = client.request('POST', target, {'action':'verify','expected_version':reviewed['version'],
                                  'reason':'Synthetic verification','method':'Synthetic call','evidence':'Synthetic evidence'})
        return status, elapsed
    results = cohort(clients[1:3], verify)
    require(sorted(s for s,_ in results) == [200,409], 'Verification race did not yield one success and one stale conflict')
    row = Occurrence.objects.get(pk=candidate['id'])
    require(row.status == 'VERIFIED' and row.version == reviewed['version']+1, 'Verification final state invalid')
    require(Verification.objects.filter(occurrence=row,action='verify').count() == 1 and
            AuditEvent.objects.filter(action='event_verify',target_id=row.pk).count() == 1, 'Verification duplicate or missing history')
    measures['verify_race'] = summarize(results)

    client = clients[0]
    workbook = make_workbook(category, venue, promoter, 500)
    before = Occurrence.objects.count()
    sample, preview = expect_json(client, 'POST', 'events/workbook/import/', 200, multipart=({'mode':'preview'}, workbook))
    require(preview['can_commit'] and preview['ready'] == 500 and Occurrence.objects.count() == before, 'Import preview incorrect or wrote records')
    measures['import_preview_500'] = summarize([sample])
    args = {'mode':'commit','confirm':'yes','token':preview['token']}
    sample, imported = expect_json(client, 'POST', 'events/workbook/import/', 201, multipart=(args,workbook))
    require(imported['created'] == 500 and len(set(imported['ids'])) == 500 and Occurrence.objects.count() == before+500, 'Import count/identity mismatch')
    require(Occurrence.objects.filter(pk__in=imported['ids'],status='DRAFT').count() == 500 and AuditEvent.objects.filter(action='event_workbook_imported',target_id__in=imported['ids']).count() == 500, 'Import state/audit mismatch')
    measures['import_commit_500'] = summarize([sample])
    status, ms, _ = client.request('POST', 'events/workbook/import/', multipart=(args,workbook))
    require(status == 400 and Occurrence.objects.count() == before+500, 'Import replay wrote duplicate rows')
    measures['import_replay'] = summarize([(status,ms)])
    status, ms, _ = client.request('POST', 'events/workbook/import/', multipart=({'mode':'preview'},make_workbook(category,venue,promoter,501)))
    require(status == 400 and Occurrence.objects.count() == before+500, '501-row import not rejected')
    measures['import_over_limit'] = summarize([(status,ms)])


def main():
    guard()
    profile = os.getenv('PERF_PROFILE', 'smoke')
    require(profile in PROFILES, 'Invalid workload profile')
    total, workers, rounds = PROFILES[profile]
    server_name, processes, threads = server_config()
    layout = configured_layout()
    os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings')
    import django
    django.setup()
    report = {'profile': profile, 'source_commit': os.getenv('GITHUB_SHA'), 'seed_occurrences':total,
              'concurrent_sessions':workers, 'rounds':rounds, 'measurements':{}, 'query_counts':{},
              'correctness_passed':False, 'latency_targets_met':False,
              'server': {'type':'gunicorn-gthread','configuration':server_name,
                         'workers':processes,'threads_per_worker':threads,
                         'conn_max_age_seconds':60, 'maximum_persistent_web_connections':processes * threads,
                         'cpu_count':os.cpu_count(),
                         'affinity_cpu_count':len(os.sched_getaffinity(0)) if hasattr(os, 'sched_getaffinity') else None}}
    if os.getenv('PERF_OPS_ATTRIBUTION') == '1':
        report['server']['executor_attribution'] = True
    comparison = os.getenv('PERF_OPS_COMPARISON') == '1'
    if comparison:
        report['exploratory_comparison'] = True
    if layout:
        report['server']['exploratory_layout'] = os.environ['PERF_R2_LAYOUT']
        report['server']['workers'] = sum(pool.workers for pool in layout)
        report['server']['threads_per_worker'] = layout[0].threads if len(layout) == 1 else None
        report['server']['pools'] = [asdict(pool) for pool in layout]
        report['server']['maximum_persistent_web_connections'] = sum(pool.threads * pool.workers for pool in layout)
    output = Path('performance-results.json')
    try:
        clients, category, venue, promoter = seed(total, workers, report)
        with tempfile.TemporaryFile() as log, ExitStack() as cleanup:
            pools = layout or (Pool('shared', PORT, processes, threads),)
            servers = []
            try:
                for pool in pools:
                    command = [sys.executable, __file__, 'serve']
                    if layout:
                        command.append(pool.name)
                    server = subprocess.Popen(command, stdout=log, stderr=log)
                    cleanup.callback(stop_server, server)
                    servers.append(server)
                    wait_for_server(server, pool.port)
                if layout:
                    for pool in pools:
                        probe_http_reuse(pool.port)
                with sample_resources(report.setdefault('legacy_diagnostics', {}), listener_port=PORT):
                    if profile == 'capacity':
                        run_capacity(clients, report)
                        return
                    run_workload(clients,category,venue,promoter,total,rounds,report)
                    report['correctness_passed'] = True
                    report['latency_targets_met'] = all(report['measurements'][key]['budget_met'] for key in BUDGET_MS)
                    report['legacy_diagnostics']['request_p95'] = request_evidence(clients)
                    if profile == 'scale':
                        from mixed_performance import run_mixed
                        for client in clients:
                            client.diagnostics.clear()
                        run_mixed(clients, category, venue, total, report)
                        report['legacy_diagnostics']['mixed_request_p95'] = request_evidence(clients)
                if profile == 'scale' and os.getenv('PERF_PUBLICATION_MIXED') == '1':
                    from publication_performance import run_publication_workload
                    run_publication_workload(clients, total, report, server_pids=[server.pid for server in servers])
                if profile == 'scale':
                    report['paired_report_date_plans'] = compare_report_date_plans(DAY)
                report['gin_index']['after_workload'] = gin_snapshot()
            finally:
                if servers:
                    report['server_exit_before_cleanup'] = servers[0].poll()
                if layout:
                    report['pool_exits_before_cleanup'] = [server.poll() for server in servers]
                cleanup.close()
                if os.getenv('PERF_OPS_OCCUPANCY') == '1':
                    report['worker_ownership'] = occupancy_evidence(log)
                if layout or os.getenv('PERF_HTTPS_PORT'):
                    report['executor_distribution'] = executor_evidence(log)
    finally:
        output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
        print(json.dumps(report,indent=2),flush=True)
    if profile == 'scale':
        require(comparison or report['latency_targets_met'], 'Scale latency budget exceeded; see retained evidence')
        require(report['mixed']['correctness_passed'] and (comparison or report['mixed']['latency_targets_met']),
                'Mixed workload qualification failed; see retained evidence')
        if os.getenv('PERF_PUBLICATION_MIXED') == '1':
            require(report['publication_mixed']['correctness_passed'] and (comparison or report['publication_mixed']['latency_targets_met']),
                    'Sustained publication workload qualification failed; see retained evidence')
        if os.getenv('PERF_PUBLICATION_ENDURANCE') == '1':
            require(report['publication_endurance']['correctness_passed'] and (comparison or report['publication_endurance']['latency_targets_met']),
                    'Publication endurance qualification failed; see retained evidence')


def wait_for_server(server, port):
    for _ in range(60):
        require(server.poll() is None, 'HTTP server exited during startup')
        connection = HTTPConnection(HOST, port, timeout=2)
        try:
            connection.request('GET', '/health/ready/')
            response = connection.getresponse()
            response.read()
            if response.status == 200:
                return
        except OSError:
            pass
        finally:
            connection.close()
        time.sleep(1)
    raise RuntimeError('HTTP server did not become ready')


def probe_http_reuse(port):
    connection = HTTPConnection(HOST, port, timeout=2)
    try:
        connection.request('GET', '/health/live/', headers={'Connection': 'keep-alive'})
        response = connection.getresponse()
        response.read()
        require(response.status == 200 and connection.sock is not None, 'Fixture socket did not remain open')
        original_socket = connection.sock
        connection.request('GET', '/health/live/', headers={'Connection': 'keep-alive'})
        response = connection.getresponse()
        response.read()
        require(response.status == 200 and connection.sock is original_socket,
                'Fixture follow-up did not use the same HTTP connection')
    finally:
        connection.close()


def stop_server(server):
    if server.poll() is not None:
        return
    server.terminate()
    try:
        server.wait(timeout=15)
    except subprocess.TimeoutExpired:
        server.kill()
        server.wait()


def serve(pool_name='shared'):
    # Production-grade WSGI server on loopback, isolated qualification only.
    guard()
    _, processes, threads = server_config()
    layout = configured_layout()
    pool = next((pool for pool in layout if pool.name == pool_name), None) if layout else Pool('shared', PORT, processes, threads)
    require(pool is not None and pool.name == pool_name, 'Unknown qualification worker pool')
    if layout:
        os.environ['PERF_WORKER_POOL'] = pool.name
    worker_class = 'operational_worker.ObservedWorker' if os.getenv('PERF_OPS_ATTRIBUTION') == '1' else 'gthread'
    os.execv(sys.executable, [sys.executable, '-m', 'gunicorn',
             '--bind', f'{HOST}:{pool.port}', '--worker-class', worker_class,
             '--workers', str(pool.workers), '--threads', str(pool.threads), '--backlog', '256',
             '--worker-connections', str(pool.connections),
             *(['--keep-alive', '30'] if os.getenv('PERF_HTTPS_PORT') else []),
             '--timeout', '180', '--graceful-timeout', '10',
             'performance_wsgi:application'])


def run_capacity(clients, report):
    """Exploratory ramp using distinct authenticated clients without acceptance budgets."""
    from events.models import Occurrence

    before = Occurrence.objects.count()
    runs = report['capacity_ramp'] = []
    for concurrency in (50, 75, 100):
        active = clients[:concurrency]
        for client in active:
            client.diagnostics.clear()
        started = time.monotonic()
        samples = []
        for _ in range(3):
            for status, elapsed, body in cohort(active, lambda client: client.request('GET', 'events/')):
                require(status == 200 and isinstance(json.loads(body)['results'], list), 'Capacity ramp retrieval failed')
                samples.append((status, elapsed))
        runs.append({'sessions': concurrency, 'listing': summarize(samples),
                     'requests_per_second': len(samples)/(time.monotonic()-started), 'boundaries': request_evidence(active)})
    require(Occurrence.objects.count() == before, 'Read-only capacity ramp changed the dataset')
    report['correctness_passed'] = True


if __name__ == '__main__':
    if sys.argv[1:2] == ['serve'] and len(sys.argv) <= 3:
        serve(*sys.argv[2:])
    else:
        require(not sys.argv[1:], 'Invalid arguments')
        main()
