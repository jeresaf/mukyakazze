"""Hosted integration over the genuine artifacts produced by the Phase 06G harness."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing
from datetime import datetime, timedelta
from hashlib import file_digest, sha256
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event as ThreadEvent
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import patch
from uuid import uuid4

from django.conf import settings
from django.contrib.auth.models import Permission
from django.contrib.sessions.models import Session
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import close_old_connections, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from openpyxl import load_workbook
from PIL import Image, PngImagePlugin
from psycopg import connect, sql

from accounts.models import User
from editorial.custody import verify_version
from editorial.models import Issue, IssueEvent, RenderJob
from editorial.render_storage import PosixCustody
from editorial.render_worker import process_next, worker_root
from events.models import Event, Occurrence, Price
from isolated_renderer import render_container
from performance_diagnostics import system_counters
from performance_qualification import summarize
from . import magazine, service
from .management.commands import reconcile_public_derivatives as derivative_cleanup
from .magazine_source import cover_path, derivative_path, derivative_root
from .magazine_transport import MAGAZINE
from .models import MagazineOutbox, MagazineRevision, Revision, Stream
from .qualification_dates import upcoming_overnight
from .qualification import ADMIN, PUBLIC, ROOT, login, post, prepare, user
from .qualification import command as event_command
from .qualification import stop_receiver
from .source import Conflict
from .transport import EVENTS, export, send, synchronize
from .wire import canonical, image_root, key_bytes, sign

CANARY = 'PHASE09C_PRIVATE_CANARY'


def public(path, status, *, headers=None):
    try:
        response = urlopen(Request(PUBLIC + path, headers=headers or {}), timeout=5)
    except HTTPError as error:
        response = error
    with response:
        assert response.status == status, (path, response.status, status)
        data = response.read()
        assert CANARY.encode() not in data
        return data


def start(profile, key, *, boot=False):
    prefix = 'PUBLIC_WEB_OPER_MAGAZINE_' if profile is MAGAZINE else 'PUBLIC_WEB_OPER_'
    env = {key: value for key, value in os.environ.items()
           if key.startswith('PUBLIC_WEB_OPER_') or key in ('PATH', 'HOME')}
    env[prefix + 'BOOTSTRAP'] = '1' if boot else '0'
    args = ['node', '--experimental-strip-types', 'operational/receive.ts']
    if profile is MAGAZINE:
        args.append('magazine')
    child = subprocess.Popen(args, cwd=ROOT / 'apps/public-web', env=env)
    try:
        for _ in range(32):
            if child.poll() is not None:
                raise AssertionError('Receiver exited before readiness')
            try:
                send(key, {'kind': 'status'}, profile)
                return child
            except OSError:
                time.sleep(.25)
        raise AssertionError('Receiver did not become ready')
    except BaseException:
        stop_receiver(child)
        raise


def qualify_event_preparation_queue(client, source):
    # Extra invented inventory exercises read-side scale independently of the
    # genuine commands that publish the weekly fixture.
    marker = 'Phase 09E queue fixture'
    eligible = 253
    events = Event.objects.bulk_create([
        Event(title=f'{marker} {index:03d}', category_id=source.event.category_id,
              created_by_id=source.event.created_by_id)
        for index in range(eligible + 2)
    ])
    occurrences = Occurrence.objects.bulk_create([
        Occurrence(event=event, venue_id=source.venue_id, starts_at=source.starts_at,
                   editorial_date=source.editorial_date, submitted_by_id=source.submitted_by_id,
                   source=CANARY, notes=CANARY, status='DRAFT' if index == eligible else 'VERIFIED',
                   is_cancelled=index == eligible + 1)
        for index, event in enumerate(events)
    ])
    Price.objects.bulk_create([Price(occurrence=row) for row in occurrences])
    workspace = ADMIN + 'publication-workspace/'
    elapsed = []
    query_counts = []
    returned = []
    for page in range(1, 12):
        started = time.monotonic()
        with CaptureQueriesContext(connection) as queries:
            response = client.get(workspace, {'stream': 'events', 'status': 'preparation',
                                               'q': marker.lower(), 'page': page})
        elapsed.append(round((time.monotonic() - started) * 1000, 2))
        query_counts.append(len(queries))
        assert response.status_code == 200, response.status_code
        assert CANARY.encode() not in response.content
        payload = response.json()
        assert payload['page'] == page and payload['has_next'] == (page < 11)
        assert len(payload['rows']) == (25 if page < 11 else 3)
        returned.extend(payload['rows'])
    assert returned == [{'source_id': str(row.pk), 'title': row.event.title} for row in occurrences[:eligible]]
    assert max(query_counts) <= 5, query_counts
    return {'eligible_rows': eligible, 'draft_rows': 1, 'cancelled_rows': 1,
            'page_elapsed_ms': elapsed, 'page_query_counts': query_counts}


def verify_occurrence(collector, verifier, event):
    actions = f"events/{event['id']}/actions/"
    submitted = post(collector, actions, {'action': 'submit', 'expected_version': event['version']}, 200)
    reviewed = post(verifier, actions, {
        'action': 'review', 'expected_version': submitted['version'], 'reason': 'Invented review',
    }, 200)
    return post(verifier, actions, {
        'action': 'verify', 'expected_version': reviewed['version'], 'reason': 'Invented verification',
        'method': 'Fixture', 'evidence': CANARY,
    }, 200)


def qualify_weekly_event(collector, verifier, preparer, original):
    # The archive is fixed, but the default public feed only shows upcoming events.
    starts, ends = upcoming_overnight(timezone.now())
    day = starts.date()
    poster_input = BytesIO()
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text('fixture-note', CANARY)
    Image.new('RGB', (40, 60), '#236860').save(poster_input, 'PNG', pnginfo=metadata)
    form = {'name': 'Invented performance poster', 'kind': 'poster', 'alt_text': 'Blue stage illustration'}
    upload = collector.post(ADMIN + 'media/', {
        **form, 'file': SimpleUploadedFile('poster.png', poster_input.getvalue(), content_type='image/png'),
    }, HTTP_X_CSRFTOKEN=collector.cookies['csrftoken'].value)
    assert upload.status_code == 201, upload.status_code
    poster = upload.json()
    event = post(collector, 'events/', {
        'title': 'Invented independent performance', 'description': 'A reviewed fictional performance.',
        'category_id': str(original.event.category_id), 'venue_id': str(original.venue_id),
        'poster_id': poster['id'],
        'starts_at': starts.isoformat(), 'ends_at': ends.isoformat(), 'editorial_date': day.isoformat(),
        'source': CANARY, 'notes': CANARY, 'price_type': 'PAID', 'amount_ugx': 20_000,
    }, 201)
    route = f"events/{event['id']}/"
    event = post(collector, route + 'ticket-tiers/', {
        'expected_version': event['version'], 'tiers': [{'tier': 'Reserved', 'kind': 'PAID', 'amount_ugx': 35_000}],
    }, 200, method='put')
    shift = timedelta(days=1)
    repeated = post(collector, route + 'repeat/', {
        'expected_version': event['version'], 'dates': [(day + shift).isoformat()],
    }, 201)
    repeat_id, = repeated['created_ids']
    repeat_route = f'events/{repeat_id}/'
    duplicate = collector.get(ADMIN + repeat_route).json()
    assert duplicate['event_id'] == event['event_id'] and duplicate['status'] == 'DRAFT'
    assert duplicate['editorial_date'] == (day + shift).isoformat()
    assert duplicate['ends_at'] == (ends + shift).isoformat()
    assert collector.get(ADMIN + repeat_route + 'ticket-tiers/').json()['tiers'][0]['amount_ugx'] == 35_000
    duplicate = post(collector, repeat_route + 'ticket-tiers/', {
        'expected_version': duplicate['version'], 'tiers': [],
    }, 200, method='put')
    duplicate = post(collector, repeat_route, {
        'expected_version': duplicate['version'], 'price_type': 'UNKNOWN', 'amount_ugx': None,
    }, 200, method='patch')
    event = verify_occurrence(collector, verifier, repeated['source'])
    duplicate = verify_occurrence(collector, verifier, duplicate)
    for selected, price in ((event, {'kind': 'from', 'amount': 20_000}),
                            (duplicate, {'kind': 'unknown', 'amount': None})):
        preview = preparer.get(ADMIN + f"public-events/{selected['id']}/").json()['preview']
        assert preview['snapshot']['event']['price'] == price
    cancelled = post(verifier, repeat_route + 'actions/', {
        'action': 'cancel', 'expected_version': duplicate['version'], 'reason': 'Invented cancellation',
    }, 200)
    assert cancelled['is_cancelled']
    assert preparer.get(ADMIN + f'public-events/{repeat_id}/').json()['preview'] is None

    first_day, last_day = day, day + shift
    filters = {'from': first_day.isoformat(), 'to': last_day.isoformat()}
    cohort = Occurrence.objects.filter(editorial_date__range=(first_day, last_day))
    response = collector.get(ADMIN + 'reports/', filters)
    assert response.status_code == 200
    assert CANARY.encode() not in response.content
    totals = response.json()
    assert totals['active'] == cohort.filter(is_cancelled=False).count()
    assert totals['cancelled'] == cohort.filter(is_cancelled=True).count()

    response = collector.get(ADMIN + 'events/workbook/export/', filters)
    assert response.status_code == 200
    with closing(load_workbook(BytesIO(response.content), read_only=True)) as workbook:
        rows = list(workbook['Event report'].iter_rows(min_row=2, values_only=True))
        assert {row[0] for row in rows} == {str(pk) for pk in cohort.values_list('pk', flat=True)}
        assert all(CANARY not in str(row) for row in rows)
        selected = {row[0]: row for row in rows}
        assert selected[event['id']][10:12] == ('VERIFIED', False)
        assert selected[repeat_id][10:12] == ('VERIFIED', True)
        tiers = {(row[0], row[1]): tuple(row[2:4])
                 for row in workbook['Ticket prices'].iter_rows(min_row=2, values_only=True)}
        assert tiers[event['id'], 'Reserved'] == ('PAID', 35_000)
        assert tiers[repeat_id, 'General'] == ('UNKNOWN', None)
    return event['id'], {'verified_occurrences': 2, 'cancelled_occurrences': 1,
                         'workbook_occurrences': len(rows), 'report_active': totals['active'],
                         'report_cancelled': totals['cancelled']}


def qualify_lost_acknowledgement(key, profile):
    source = profile.stream_model.objects.get(pk=1)
    cursor = send(key, {'kind': 'status'}, profile)
    watermark, entries = export(cursor, profile)
    assert entries and watermark['sequence'] == entries[-1]['sequence'] > source.acknowledged
    ack = checked_batch(key, profile, watermark, entries)
    # Stop before writing the source checkpoint, as if the response was lost.
    assert ack['sequence'] == watermark['sequence'] and not ack['quarantine']
    source.refresh_from_db()
    assert source.acknowledged < ack['sequence']
    started = time.monotonic()
    assert synchronize(key, profile)
    source.refresh_from_db()
    assert source.acknowledged == ack['sequence'] == source.sequence
    assert source.acknowledged_digest == ack['digest'] == source.digest
    return {'sequence': source.sequence, 'recovery_ms': round((time.monotonic() - started) * 1000, 2)}


def checked_batch(key, profile, watermark, entries, *, reject=False):
    body = canonical({'watermark': watermark, 'entries': entries})
    try:
        result = send(key, {'kind': 'batch', 'reconcile': True, 'message': {
            'body': body.decode(), 'mac': sign(key, profile.domain + ' batch', body),
        }}, profile)
    except Conflict:
        if reject:
            return
        raise
    assert not reject, 'Receiver accepted invalid publication evidence'
    return result


def qualify_batch_faults(key, profile, url, other_url):
    cursor = send(key, {'kind': 'status'}, profile)
    watermark, _ = export(cursor, profile)
    latest = profile.outbox_model.objects.get(sequence=cursor['sequence']).entry
    ack = checked_batch(key, profile, watermark, [latest])
    assert ack['sequence'] == cursor['sequence'] and not ack['quarantine']
    issued = watermark['issuedAt']
    for issued_at in (issued - 31_000, issued + 60_000):
        checked_batch(key, profile, {**watermark, 'issuedAt': issued_at}, [], reject=True)
        assert send(key, {'kind': 'observe'}, profile)['issuedAt'] == issued
    alternate = ('0' if latest['previous'][0] != '0' else '1') + latest['previous'][1:]
    checked_batch(key, profile, watermark, [{**latest, 'previous': alternate}], reject=True)
    assert send(key, {'kind': 'status'}, profile)['quarantine']
    public(url, 503)
    public(other_url, 200)
    assert synchronize(key, profile)
    public(url, 200)


def qualify_withdrawal_gap(key, profile, url, unaffected_url):
    cursor = send(key, {'kind': 'status'}, profile)
    watermark, entries = export(cursor, profile)
    assert entries and watermark['sequence'] > cursor['sequence']
    checked_batch(key, profile, watermark, [], reject=True)
    applied = send(key, {'kind': 'status'}, profile)
    assert applied['sequence'] == cursor['sequence'] and applied['target'] == watermark['sequence']
    assert applied['quarantine']
    public(url, 503)
    public(unaffected_url, 200)
    assert synchronize(key, profile)


def source_database_tools():
    cfg = connection.settings_dict
    assert cfg['NAME'] == 'phase09c_ci'
    return {**os.environ, 'PGDATABASE': cfg['NAME'], 'PGUSER': cfg['USER'],
            'PGPASSWORD': cfg['PASSWORD'], 'PGHOST': cfg['HOST'], 'PGPORT': str(cfg['PORT'])}


def schema_fingerprint(env):
    with connect(dbname=env['PGDATABASE'], user=env['PGUSER'], password=env['PGPASSWORD'],
                 host=env['PGHOST'], port=env['PGPORT'], connect_timeout=5) as database:
        with database.cursor() as cursor:
            cursor.execute("""
                WITH relations AS (
                    SELECT c.* FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                    WHERE n.nspname = 'public'
                ), definitions AS (
                    SELECT 'relation' AS kind, relname AS name,
                        jsonb_build_array(relkind, relpersistence, pg_get_userbyid(relowner),
                                          relacl, relrowsecurity, relforcerowsecurity) AS definition
                    FROM relations WHERE relkind IN ('r', 'p', 'S', 'v', 'm')
                    UNION ALL
                    SELECT 'columns', c.relname,
                        jsonb_agg(jsonb_build_array(a.attname, format_type(a.atttypid, a.atttypmod),
                            a.attnotnull, a.attidentity, a.attgenerated, a.attacl,
                            pg_get_expr(d.adbin, d.adrelid)) ORDER BY a.attnum)
                    FROM relations c JOIN pg_attribute a ON a.attrelid = c.oid
                    LEFT JOIN pg_attrdef d ON d.adrelid = c.oid AND d.adnum = a.attnum
                    WHERE c.relkind IN ('r', 'p', 'v', 'm') AND a.attnum > 0 AND NOT a.attisdropped
                    GROUP BY c.relname
                    UNION ALL
                    SELECT 'constraint', c.relname || '.' || k.conname, to_jsonb(pg_get_constraintdef(k.oid))
                    FROM relations c JOIN pg_constraint k ON k.conrelid = c.oid WHERE k.contype <> 'c'
                    UNION ALL
                    SELECT 'index', c.relname, to_jsonb(pg_get_indexdef(c.oid))
                    FROM relations c JOIN pg_index i ON i.indexrelid = c.oid WHERE i.indpred IS NULL
                    UNION ALL
                    SELECT 'trigger', c.relname || '.' || t.tgname,
                        jsonb_build_array(t.tgenabled, pg_get_triggerdef(t.oid))
                    FROM relations c JOIN pg_trigger t ON t.tgrelid = c.oid WHERE NOT t.tgisinternal
                    UNION ALL
                    SELECT 'function', p.proname || '(' || pg_get_function_identity_arguments(p.oid) || ')',
                        to_jsonb(pg_get_functiondef(p.oid))
                    FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
                    WHERE n.nspname = 'public' AND p.prokind IN ('f', 'p')
                    UNION ALL
                    SELECT 'sequence', c.relname, to_jsonb(s) - 'seqrelid'
                    FROM relations c JOIN pg_sequence s ON s.seqrelid = c.oid
                    UNION ALL
                    SELECT 'view', c.relname, to_jsonb(pg_get_viewdef(c.oid))
                    FROM relations c WHERE c.relkind IN ('v', 'm')
                )
                SELECT kind, name, definition::text FROM definitions ORDER BY kind, name, definition::text
            """)
            definitions = {f'{kind}:{name}': definition for kind, name, definition in cursor.fetchall()}
            cursor.execute("""
                SELECT 'constraint:' || c.relname || '.' || k.conname, c.relname,
                    jsonb_build_array(k.convalidated, k.connoinherit, k.condeferrable, k.condeferred),
                    pg_get_expr(k.conbin, c.oid)
                FROM pg_constraint k JOIN pg_class c ON c.oid = k.conrelid
                JOIN pg_namespace ns ON ns.oid = c.relnamespace
                WHERE ns.nspname = 'public' AND k.contype = 'c'
                UNION ALL
                SELECT 'index:' || idx.relname, c.relname,
                    jsonb_build_array(split_part(pg_get_indexdef(idx.oid), ' WHERE ', 1),
                                      i.indisvalid, i.indisready),
                    pg_get_expr(i.indpred, c.oid)
                FROM pg_index i JOIN pg_class idx ON idx.oid = i.indexrelid
                JOIN pg_class c ON c.oid = i.indrelid JOIN pg_namespace ns ON ns.oid = c.relnamespace
                WHERE ns.nspname = 'public' AND i.indpred IS NOT NULL
            """)
            for identifier, relation, metadata, expression in cursor.fetchall():
                # A dump/restore can reparse equivalent constant-array casts differently.
                # PostgreSQL folds the casts when planning this projection without executing it.
                cursor.execute(sql.SQL('EXPLAIN (VERBOSE, COSTS OFF, FORMAT JSON) SELECT ({}) FROM {} LIMIT 0')
                               .format(sql.SQL(expression), sql.Identifier('public', relation)))
                planned = cursor.fetchone()[0][0]['Plan']['Output']
                definitions[identifier] = json.dumps([metadata, planned], separators=(',', ':'))
            return {name: sha256(definition.encode()).hexdigest() for name, definition in definitions.items()}


def verify_clone_schema(env, expected):
    restored = schema_fingerprint(env)
    changes = sorted(key for key in expected.keys() | restored.keys() if expected.get(key) != restored.get(key))
    assert not changes, ('Restored schema objects changed', changes)
    return schema_digest(restored)


def schema_digest(definitions):
    return sha256(json.dumps(definitions, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def qualify_older_source(dump, profiles, expected_schema, custody_id):
    cfg = connection.settings_dict
    source = cfg['NAME']
    env = source_database_tools()
    destination = 'phase09c_restored_' + uuid4().hex
    cursors = [(profile, send(key, {'kind': 'status'}, profile)) for key, profile in profiles]
    clone_env = {**env, 'POSTGRES_DB': destination, 'PGDATABASE': destination}
    candidate_manage = [sys.executable, str(ROOT / 'backend/manage.py')]
    prior_manage = [sys.executable, str(Path(os.environ['MUK_PHASE09E_PRIOR_ROOT']) / 'backend/manage.py')]
    evidence = {'backup_schema_sha256': schema_digest(expected_schema),
                'schema_objects': len(expected_schema), 'previous_application': os.environ['MUK_PHASE09E_PRIOR_SHA'],
                'streams': {}}
    with dump.open('rb') as data:
        evidence['backup_sha256'] = file_digest(data, 'sha256').hexdigest()
    with connection.cursor() as cursor:
        cursor.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(destination)))
    try:
        with dump.open('rb') as data:
            subprocess.run(['pg_restore', '--exit-on-error', '--single-transaction', '--no-owner', '--dbname', destination],
                           stdin=data, env=env, capture_output=True, check=True, timeout=45)
        verify_clone_schema(clone_env, expected_schema)
        subprocess.run([*candidate_manage, 'migrate', '--noinput'], env=clone_env, check=True, timeout=45)
        subprocess.run([*prior_manage, 'migrate', '--check'], env=clone_env, check=True, timeout=45)
        subprocess.run([*prior_manage, 'check'], env=clone_env, check=True, timeout=45)
        probe = """
import json
import os
from django.contrib.auth import get_user_model
from editorial.custody import verify_version
from editorial.models import ArtifactVersion
from editorial.render_storage import PosixCustody
actor = get_user_model().objects.get(email='magazine-public-release@example.test')
custody = ArtifactVersion.objects.get(pk=os.environ['MUK_PHASE09E_CUSTODY'])
verify_version(PosixCustody(), custody)
print(json.dumps({'permissions': sorted(actor.get_all_permissions()), 'manifest': custody.manifest_sha256}))
"""
        outputs = []
        for manage in (candidate_manage, prior_manage):
            output = subprocess.check_output([*manage, 'shell', '--no-imports', '-c', probe],
                                             env={**clone_env, 'MUK_PHASE09E_CUSTODY': custody_id}, timeout=45)
            outputs.append(json.loads(output))
        assert outputs[0] == outputs[1] and magazine.RELEASE in outputs[0]['permissions']
        evidence['application_probe'] = outputs[0]
        evidence['restored_schema_sha256'] = verify_clone_schema(clone_env, expected_schema)
        connection.close()
        cfg['NAME'] = destination
        executor = MigrationExecutor(connection)
        executor.loader.check_consistent_history(connection)
        assert not executor.migration_plan(executor.loader.graph.leaf_nodes())
        evidence['applied_migrations'] = sorted(executor.loader.applied_migrations)
        for profile, receiver in cursors:
            older = profile.stream_model.objects.get(pk=1)
            assert older.sequence < receiver['target']
            try:
                export(receiver, profile)
            except Conflict as error:
                assert str(error) == 'Source does not cover trusted operational history.'
            else:
                raise AssertionError('An older source vouched for later trusted history')
            evidence['streams'][profile.stream_id] = {
                'source_sequence': older.sequence, 'source_digest': older.digest,
                'trusted_target_sequence': receiver['target'], 'receiver_digest': receiver['digest'],
                'older_source_rejected': True,
            }
        return evidence
    finally:
        connection.close()
        cfg['NAME'] = source
        with connection.cursor() as cursor:
            cursor.execute(sql.SQL('DROP DATABASE {}').format(sql.Identifier(destination)))


def qualify_concurrent_reads(collector, release, date, edition_api, cover_api, cover_digest, private_digest):
    recipient = Client(enforce_csrf_checks=True, HTTP_HOST='127.0.0.1')
    recipient.get(ADMIN + 'auth/session/')
    post(recipient, 'auth/login/', {'email': 'recipient@magazine.example.test',
                                    'password': os.environ['MUK_06G_PASSWORD']}, 200)
    receipts = '/api/v1/magazine-receipts/'
    grant, = recipient.get(receipts).json()['results']
    operations = {
        'admin_listing': (collector, ADMIN + 'events/', {'page': 1}),
        'admin_reporting': (collector, ADMIN + 'reports/', {'from': date, 'to': date}),
        'event_preparation_queue': (release, ADMIN + 'publication-workspace/', {'stream': 'events'}),
        'released_event_queue': (release, ADMIN + 'publication-workspace/',
                                 {'stream': 'events', 'status': 'released'}),
        'magazine_queue': (release, ADMIN + 'publication-workspace/', {'stream': 'magazine', 'status': 'released'}),
        'public_events': (None, '/api/public/v1/events', {}),
        'public_edition': (None, edition_api, {}),
        'public_cover': (None, cover_api, {}),
        'private_pdf': (recipient, f"{receipts}{grant['id']}/artifacts/magazine.pdf/", {}),
    }

    def exercise(name, staff, path, filters):
        client = None
        samples, counts, windows = [], [], []
        try:
            if staff:
                client = Client(enforce_csrf_checks=True, HTTP_HOST='127.0.0.1')
                client.cookies = staff.cookies.copy()
            rounds = 4 if name == 'private_pdf' else 12
            for _ in range(rounds):
                window_start = timezone.now()
                started = time.monotonic()
                if client:
                    with CaptureQueriesContext(connection) as queries:
                        response = client.get(path, filters)
                    assert response.status_code == 200, (name, response.status_code)
                    if name == 'private_pdf':
                        assert response.headers['Cache-Control'] == 'private, no-store'
                        with closing(response):
                            digest = sha256()
                            for chunk in response.streaming_content:
                                digest.update(chunk)
                            assert digest.hexdigest() == private_digest
                    elif name in ('released_event_queue', 'magazine_queue'):
                        rows = response.json()['rows']
                        assert len(rows) == 1 and not response.json()['has_next']
                    else:
                        assert response.json()
                    counts.append(len(queries))
                else:
                    data = public(path, 200)
                    if name == 'public_cover':
                        assert sha256(data).hexdigest() == cover_digest
                    elif name == 'public_events':
                        assert len(json.loads(data)['events']) == 1
                    else:
                        assert json.loads(data)['edition']['download'] is None
                samples.append((200, (time.monotonic() - started) * 1000))
                windows.append((window_start, timezone.now()))
            return {'latency': summarize(samples), 'sql_queries_max': max(counts, default=None),
                    'windows': windows}
        finally:
            connection.close()

    before = system_counters()
    with ThreadPoolExecutor(max_workers=len(operations)) as pool:
        futures = {name: pool.submit(exercise, name, *operation) for name, operation in operations.items()}
        measurements = {name: future.result(timeout=20) for name, future in futures.items()}
    return {'lanes': measurements, 'runner_before': before, 'runner_after': system_counters()}


def exercise_weekly_writes(collector, verifier, editor, original):
    days_since_thursday = (original.editorial_date.weekday() - 3) % 7
    week = original.editorial_date + timedelta(days=14 - days_since_thursday)
    issue = post(editor, 'issues/', {'number': 609, 'week_start': week.isoformat()}, 201)
    measurements = {'event_intake': [], 'editorial_updates': []}
    counts = {'event_intake': [], 'editorial_updates': []}
    windows = {'event_intake': [], 'editorial_updates': []}
    verified_ids = []
    initial_version = issue['version']
    for index in range(4):
        window_start = timezone.now()
        started = time.monotonic()
        with CaptureQueriesContext(connection) as queries:
            record = post(collector, 'events/', {
                'title': f'Concurrent invented occurrence {index}',
                'category_id': str(original.event.category_id), 'venue_id': str(original.venue_id),
                'starts_at': original.starts_at.isoformat(), 'editorial_date': original.editorial_date.isoformat(),
                'source': CANARY, 'price_type': 'UNKNOWN', 'amount_ugx': None,
            }, 201)
            assert verify_occurrence(collector, verifier, record)['status'] == 'VERIFIED'
        verified_ids.append(record['id'])
        windows['event_intake'].append((window_start, timezone.now()))
        counts['event_intake'].append(len(queries))
        measurements['event_intake'].append((200, (time.monotonic() - started) * 1000))

        window_start = timezone.now()
        started = time.monotonic()
        with CaptureQueriesContext(connection) as queries:
            issue = post(editor, f"issues/{issue['id']}/", {
                'expected_version': issue['version'], 'picks_intro': f'Invented draft notes {index}',
            }, 200, method='patch')
        windows['editorial_updates'].append((window_start, timezone.now()))
        counts['editorial_updates'].append(len(queries))
        measurements['editorial_updates'].append((200, (time.monotonic() - started) * 1000))
    assert Occurrence.objects.filter(pk__in=verified_ids, status='VERIFIED').count() == 4
    stored_issue = Issue.objects.get(pk=issue['id'])
    assert stored_issue.version == initial_version + 4 == issue['version']
    assert stored_issue.picks_intro == 'Invented draft notes 3'
    return {name: {'latency': summarize(samples), 'sql_queries_max': max(counts[name]),
                   'windows': windows[name]}
            for name, samples in measurements.items()}


def qualify_renderer_overlap(editor, source_job, workload):
    path = f'issues/{source_job.issue_id}/publications/renders/'
    requested = post(editor, path, {
        'request_id': str(uuid4()), 'expected_version': source_job.issue_version,
        'fingerprint': source_job.fingerprint, 'decision_id': str(source_job.decision_id),
    }, 202)
    queued = RenderJob.objects.get(pk=requested['id'])
    assert queued.state == RenderJob.State.QUEUED and queued.snapshot_sha256 == source_job.snapshot_sha256
    queue_depth = RenderJob.objects.filter(state=RenderJob.State.QUEUED).count()
    launched = ThreadEvent()
    render_window = {}

    def launch(name, source, destination, digest, image, container_changed, before_start, **options):
        def observed_start(_container_id):
            launched.set()

        def record_window(state):
            render_window['start'] = datetime.fromisoformat(state['StartedAt'])
            render_window['end'] = datetime.fromisoformat(state['FinishedAt'])

        return render_container(name, source, destination, digest, image, container_changed,
                                before_start, qualification_observer=observed_start,
                                qualification_finished=record_window, **options)

    def render():
        try:
            return process_next(worker_root(os.environ['MUK_RENDER_SCRATCH']), 'phase09e-overlap',
                                os.environ['MUK_06G_IMAGE'], launch=launch)
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(render)
        deadline = time.monotonic() + 20
        while not launched.wait(.05):
            if future.done():
                future.result()
                raise AssertionError('The isolated renderer did not start')
            assert time.monotonic() < deadline, 'The isolated renderer did not start'
        workload_start = timezone.now()
        samples = workload()
        workload_end = timezone.now()
        assert future.result(timeout=100) == queued.pk
    queued.refresh_from_db()
    assert queued.state == RenderJob.State.SUCCEEDED and queued.image_id == source_job.image_id
    overlap = min(workload_end, render_window['end']) - max(workload_start, render_window['start'])
    for lane in samples['lanes'].values():
        windows = lane.pop('windows')
        lane['render_overlapping_operations'] = sum(
            max(start, render_window['start']) < min(end, render_window['end'])
            for start, end in windows
        )
        lane['operation_intervals'] = [
            {'start': start.isoformat(), 'end': end.isoformat(),
             'render_overlap_ms': round(max(0, (
                 min(end, render_window['end']) - max(start, render_window['start'])
             ).total_seconds()) * 1_000, 3)}
            for start, end in windows
        ]
    verify_version(PosixCustody(), queued.custody)
    samples['renderer'] = {
        'queue_depth_before_claim': queue_depth, 'page_count': queued.page_count,
        'container_started_at': render_window['start'].isoformat(),
        'container_finished_at': render_window['end'].isoformat(),
        'custody_manifest_sha256': queued.custody.manifest_sha256,
        'queue_ms': round((queued.started_at - queued.created_at).total_seconds() * 1_000, 2),
        'render_ms': round((queued.finished_at - queued.started_at).total_seconds() * 1_000, 2),
        'workload_overlap_ms': round(overlap.total_seconds() * 1_000, 2),
    }
    return samples


def run():
    db = settings.DATABASES['default']
    assert os.environ.get('GITHUB_ACTIONS') == 'true' and settings.PUBLIC_MAGAZINE and settings.EVENT_PUBLICATION
    assert (db['NAME'], db['USER'], db['HOST'], str(db['PORT'])) == (
        'phase09c_ci', 'phase09c_ci', '127.0.0.1', '5547',
    )
    assert not MagazineOutbox.objects.exists()
    root = Path(os.environ['MUK_06G_FIXTURES'])
    fixture = json.loads((root / 'browser.json').read_text())
    issue, prior, current = fixture['issue'], *fixture['editions']
    report = {'commit': os.environ['GITHUB_SHA'], 'renderer': os.environ['MUK_06G_IMAGE'], 'complete': False}
    report_path = root / 'operational-magazine.json'

    def checkpoint(stage, **results):
        report.update(stage=stage, **results)
        report_path.write_text(json.dumps(report, indent=2) + '\n')

    checkpoint('private_render_evidence_verified_in_preceding_stage',
               source_custody=current['custody'], source_snapshot_sha256=current['snapshot'],
               source_private_artifacts=current['downloads'])
    preparer, authorizer, release, emergency = map(login, (
        user('magazine-public-preparer', magazine.PREPARE, magazine.AUTHORIZE, service.PREPARE),
        user('magazine-public-authorizer', magazine.AUTHORIZE, magazine.RELEASE, service.AUTHORIZE),
        user('magazine-public-release', magazine.RELEASE, service.RELEASE),
        user('magazine-public-emergency', magazine.EMERGENCY),
    ))
    editor = User.objects.get(email='editor@magazine.example.test')
    permission = Permission.objects.get(content_type__app_label='publishing', codename='authorize_public_magazine')
    editor.user_permissions.add(permission)
    approval_user = User.objects.get(email='magazine-public-authorizer@example.test')
    contributor = login_existing(editor)
    unaffiliated = login(user('magazine-unaffiliated'))
    event_staff = login(user('magazine-event-only-staff', service.RELEASE))
    stale = login(user('magazine-revoked-session', magazine.RELEASE))
    Session.objects.filter(session_key=stale.cookies['sessionid'].value).delete()
    collector = login(user('magazine-event-collector', 'events.view_occurrence', 'events.add_occurrence',
                           'events.change_occurrence', 'events.manage_all_occurrences', 'catalog.add_mediaasset'))
    verifier = login(user('magazine-event-verifier', 'events.view_occurrence', 'events.review_occurrence'))
    workbook_actor = user('editorial-workbook-browser', 'editorial.view_issue', 'editorial.change_issue')
    original = IssueEvent.objects.filter(issue_id=issue).order_by('rank', 'pk').first().occurrence
    occurrence, weekly_samples = qualify_weekly_event(collector, verifier, preparer, original)
    checkpoint('weekly_event_and_workbook_reconciled', weekly_event_samples=weekly_samples)
    path = f'issues/{issue}/public-magazine/'
    busy_commands = {}

    def command(client, action, expected=200, **fields):
        payload = {
            'request_id': str(uuid4()), 'reason': 'Invented public review', 'action': action, **fields,
        }
        deadline = time.monotonic() + 3
        while True:
            response = client.post(ADMIN + path, payload, content_type='application/json',
                                   HTTP_X_CSRFTOKEN=client.cookies['csrftoken'].value)
            if (response.status_code != 503 or time.monotonic() >= deadline or
                    response.json().get('message') != 'Magazine inputs are busy. Refresh and retry.'):
                assert response.status_code == expected, (action, response.status_code, response.content[:500])
                return response.json()
            busy_commands[action] = busy_commands.get(action, 0) + 1
            time.sleep(.1)

    evidence = {
        'rights_until': (timezone.now() + timedelta(hours=1)).isoformat(),
        'review': {name: CANARY for name in ('rights', 'privacy', 'redistribution', 'accessible_reading')},
    }
    command(preparer, 'prepare', 409, custody=prior['custody'], **evidence)
    command(preparer, 'prepare', 409, custody=str(uuid4()), **evidence)
    first = command(preparer, 'prepare', custody=current['custody'], **evidence)['id']
    revision = MagazineRevision.objects.get(pk=first)
    assert revision.source_binding['snapshot'] == current['snapshot']
    approval_fields = {'revision': first, 'snapshot_digest': revision.snapshot_digest}
    command(release, 'release', 409, revision=first)
    command(stale, 'release', 403, revision=first)
    command(preparer, 'approve', 403, **approval_fields)
    command(contributor, 'approve', 403, **approval_fields)
    command(authorizer, 'approve', 409, revision=first, snapshot_digest='0' * 64)
    command(authorizer, 'approve', **approval_fields)
    command(authorizer, 'release', 409, revision=first)
    public('/api/public/v1/editions', 503)
    assert preparer.get(ADMIN + path + first + '/cover/').status_code == 200
    assert unaffiliated.get(ADMIN + path + first + '/cover/').status_code == 403

    workspace = ADMIN + 'publication-workspace/'
    previous_count = release.get(workspace).json()['streams']['events']['counts']['preparation']
    scaled_queue = qualify_event_preparation_queue(release, Occurrence.objects.get(pk=occurrence))
    assert release.get(workspace).json()['streams']['events']['counts']['preparation'] == (
        previous_count + scaled_queue['eligible_rows']
    )
    event_id = prepare(preparer, occurrence)['id']
    staged_image = Revision.objects.get(pk=event_id).snapshot['image']
    staged_name = staged_image['sha256'] + '.png'
    staged_inventory = StringIO()
    call_command('reconcile_public_derivatives', 'events', stdout=staged_inventory)
    staged_report = json.loads(staged_inventory.getvalue())
    assert (image_root() / staged_name).is_file()
    assert staged_name not in staged_report['candidates'] and not staged_report['missing']
    event_command(preparer, occurrence, 'submit', revision=event_id)
    event_command(authorizer, occurrence, 'approve', revision=event_id)
    event_command(release, occurrence, 'release', revision=event_id)
    event_key, magazine_key = key_bytes(), key_bytes('MUK_PUBLIC_MAGAZINE_KEY')

    for stream in ('events', 'magazine'):
        unavailable = release.get(workspace + f'{stream}/projection/')
        assert unavailable.status_code == 200
        assert unavailable.json() == {
            'transport': 'unavailable', 'projection': 'unconfirmed', 'recovery': 'unconfirmed',
        }
    assert event_staff.get(workspace + 'magazine/projection/').status_code == 403

    with ExitStack() as processes:
        profiles = ((event_key, EVENTS), (magazine_key, MAGAZINE))
        for key, profile in profiles:
            processes.callback(stop_receiver, start(profile, key, boot=True))
        event_recovery = qualify_lost_acknowledgement(event_key, EVENTS)
        assert synchronize(magazine_key, MAGAZINE)
        event, = json.loads(public('/api/public/v1/events', 200))['events']
        public_event = json.loads(public('/api/public/v1/events/' + event['slug'], 200))['event']
        assert public_event['price'] == {'kind': 'from', 'amount': 20_000}
        poster_path = public_event['asset']['src']
        poster_bytes = public(poster_path, 200)
        assert poster_path.endswith(sha256(poster_bytes).hexdigest())
        with Image.open(BytesIO(poster_bytes)) as poster:
            assert poster.size == (40, 60) and not poster.info
        html = public('/events/' + event['slug'], 200)
        assert b'Invented independent performance' in html and occurrence.encode() not in html
        assert json.loads(public('/api/public/v1/editions', 200))['editions'] == []
        payload = {'request_id': str(uuid4()), 'reason': 'Explicit release', 'action': 'release', 'revision': first}
        def retry_release():
            concurrent = Client(enforce_csrf_checks=True, HTTP_HOST='127.0.0.1')
            concurrent.cookies = release.cookies.copy()
            try:
                return post(concurrent, path, payload, 200)['id']
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            attempts = [pool.submit(retry_release) for _ in range(2)]
            assert [attempt.result(timeout=10) for attempt in attempts] == [first, first]
        assert MagazineOutbox.objects.count() == 1
        magazine_recovery = qualify_lost_acknowledgement(magazine_key, MAGAZINE)
        detail = revision.snapshot['detail']
        api = '/api/public/v1/editions/' + detail['slug']
        events_api = '/api/public/v1/events'
        assert synchronize(event_key, EVENTS)
        qualify_batch_faults(event_key, EVENTS, events_api, api)
        qualify_batch_faults(magazine_key, MAGAZINE, api, events_api)

        def asset(item):
            return f"/api/public/v1/edition-assets/{item['id']}/{item['revision']}/{item['cover']['id']}"

        old_asset = asset(detail)
        data = public(old_asset, 200)
        assert sha256(data).hexdigest() == detail['cover']['sha256']
        with Image.open(BytesIO(data)) as image:
            assert image.size == (640, 800) and not image.info
        public(old_asset, 416, headers={'Range': 'bytes=0-1'})
        assert json.loads(public(api, 200))['edition'] == detail
        assert json.loads(public('/api/public/v1/editions', 200))['editions'][0]['revision'] == first
        subprocess.run(['node', 'operational/magazine-browser.mjs'], cwd=ROOT / 'apps/public-web',
                       check=True, timeout=30, env={**os.environ, 'PHASE09C_TEST_SLUG': detail['slug'],
                                                    'PHASE09E_EVENT_SLUG': event['slug']})

        samples = {'scaled_event_preparation': scaled_queue}
        for name, path_and_query in {
            'overview': workspace,
            'event_queue': workspace + '?stream=events&status=released&q=Invented',
            'magazine_queue': workspace + '?stream=magazine&status=released',
        }.items():
            started = time.monotonic()
            with CaptureQueriesContext(connection) as queries:
                response = release.get(path_and_query)
            assert response.status_code == 200, (name, response.status_code)
            samples[name] = {'queries': len(queries), 'elapsed_ms': round((time.monotonic() - started) * 1000, 2)}
            assert len(queries) <= (10 if name == 'overview' else 5), (name, len(queries))
            if name == 'overview':
                assert set(response.json()['streams']) == {'events', 'magazine'}
                assert all(value['counts']['released'] == 1 and value['synchronization']['pending'] == 0
                           for value in response.json()['streams'].values())
            else:
                assert len(response.json()['rows']) == 1 and not response.json()['has_next']
        assert release.get(workspace + '?stream=events&page=401').status_code == 400
        assert set(event_staff.get(workspace).json()['streams']) == {'events'}
        assert event_staff.get(workspace + '?stream=magazine').status_code == 403
        assert set(emergency.get(workspace).json()['streams']) == {'magazine'}
        assert emergency.get(workspace + '?stream=events').status_code == 403
        assert unaffiliated.get(workspace).status_code == 403
        for stream in ('events', 'magazine'):
            status = release.get(workspace + f'{stream}/projection/').json()
            assert status['projection'] == 'fresh' and status['recovery'] == 'current' and status['verified_at'], status
        magazine_probe = workspace + f'magazine/{issue}/{first}/public/'
        event_probe = workspace + f'events/{occurrence}/{event_id}/public/'
        assert release.get(magazine_probe).json()['status'] == 'available'
        assert release.get(event_probe).json()['status'] == 'available'
        workbook_editor = login(workbook_actor)
        template = workbook_editor.get(ADMIN + 'issues/workbook/')
        assert template.status_code == 200
        workbook = load_workbook(BytesIO(template.content))
        workbook['Issue']['C2'] = 900001
        workbook['Issue']['D2'] = '2030-01-03'
        workbook['Cover']['B2'] = 'Invented browser workbook'
        workbook_path = root / 'editorial-browser-fixture.xlsx'
        workbook.save(workbook_path)
        workbook.close()
        subprocess.run(['node', 'operational/publication-workspace-browser.mjs'], cwd=ROOT / 'apps/public-web',
                       check=True, timeout=30, env={**os.environ,
                           'PHASE09D_SESSION': release.cookies['sessionid'].value,
                           'PHASE09EF_EDITOR_SESSION': workbook_editor.cookies['sessionid'].value,
                           'PHASE09EF_EDITORIAL_WORKBOOK': str(workbook_path)})
        workbook_issue = Issue.objects.get(number=900001)
        assert workbook_issue.version == 1 and workbook_issue.cover_name == 'Invented browser workbook'
        assert (workbook_issue.grid_day - workbook_issue.week_start).days == 1

        assert synchronize(event_key, EVENTS)
        assert synchronize(magazine_key, MAGAZINE)
        def workload():
            def writes():
                try:
                    return exercise_weekly_writes(collector, verifier, contributor, original)
                finally:
                    connection.close()

            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(writes)
                result = qualify_concurrent_reads(collector, release, original.editorial_date.isoformat(),
                                                  api, old_asset, detail['cover']['sha256'],
                                                  current['downloads']['magazine.pdf'])
                result['lanes'].update(future.result(timeout=20))
            return result

        mixed_samples = qualify_renderer_overlap(contributor, revision.custody.job, workload)
        checkpoint('overlapping_workload_measured', concurrent_workload_samples=mixed_samples,
                   administrative_workspace_samples=samples)
        missing_overlap = [name for name, lane in mixed_samples['lanes'].items()
                           if not lane['render_overlapping_operations']]
        assert not missing_overlap, ('No renderer overlap for required workload lanes', missing_overlap)
        assert synchronize(event_key, EVENTS)
        assert synchronize(magazine_key, MAGAZINE)
        work = Path(processes.enter_context(TemporaryDirectory(prefix='source-restore-', dir=root.parent)))
        dump = work / 'before-withdrawal.dump'
        backup_schema = schema_fingerprint(source_database_tools())
        with dump.open('wb') as target:
            subprocess.run(['pg_dump', '--format=custom', '--no-owner'], env=source_database_tools(),
                           stdout=target, stderr=subprocess.PIPE, check=True, timeout=45)
        assert synchronize(event_key, EVENTS)
        assert synchronize(magazine_key, MAGAZINE)
        rejected = command(preparer, 'prepare', custody=current['custody'], **evidence)['id']
        rejected_row = MagazineRevision.objects.get(pk=rejected)
        command(authorizer, 'reject', revision=rejected, snapshot_digest=rejected_row.snapshot_digest)
        command(release, 'release', 409, revision=rejected)
        assert len(release.get(workspace + '?stream=magazine&status=rejected').json()['rows']) == 1
        assert release.get(workspace).json()['streams']['magazine']['counts']['rejected'] == 1

        replacement_event = prepare(preparer, occurrence, with_image=False)['id']
        event_command(preparer, occurrence, 'submit', revision=replacement_event)
        event_command(authorizer, occurrence, 'approve', revision=replacement_event)
        event_command(release, occurrence, 'release', revision=replacement_event)
        assert synchronize(event_key, EVENTS)
        public(poster_path, 404)
        assert len(release.get(workspace + '?stream=events&status=superseded').json()['rows']) == 1
        assert release.get(workspace + f'events/{occurrence}/{replacement_event}/public/').json()['status'] == 'available'

        for variable, other in (('PUBLIC_WEB_OPER_ANCHOR', (api, 200)), (
            'PUBLIC_WEB_OPER_MAGAZINE_ANCHOR', ('/api/public/v1/events', 200),
        )):
            anchor = Path(os.environ[variable])
            held = anchor.with_suffix('.held')
            anchor.rename(held)
            try:
                public(*other)
                public(api if 'MAGAZINE' in variable else '/api/public/v1/events', 503)
            finally:
                held.rename(anchor)

        event_snapshot = Path(os.environ['PUBLIC_WEB_OPER_PROJECTION'])
        event_backup = root / 'events-before-withdrawal.sqlite'
        with closing(sqlite3.connect(event_snapshot)) as source, closing(sqlite3.connect(event_backup)) as target:
            source.backup(target)
        event_withdrawal_start = time.monotonic()
        event_command(release, occurrence, 'withdraw', revision=replacement_event)
        qualify_withdrawal_gap(event_key, EVENTS, events_api, api)
        assert release.get(workspace + f'events/{occurrence}/{replacement_event}/public/').json()['status'] == 'withdrawal_confirmed'
        event_withdrawal_ms = round((time.monotonic() - event_withdrawal_start) * 1000)
        assert event_withdrawal_ms < 60_000
        public(api, 200)

        event_history = Stream.objects.values_list('sequence', 'digest', 'acknowledged_digest').get(pk=1)
        event_root = image_root()
        event_environment = EVENTS.environment()
        (event_root / '.disposable-environment').write_text(event_environment)
        event_orphan_bytes = b'invented unreferenced event derivative'
        event_orphan = event_root / (sha256(event_orphan_bytes).hexdigest() + '.png')
        event_orphan.write_bytes(event_orphan_bytes)
        historical_poster = event_root / (sha256(poster_bytes).hexdigest() + '.png')
        event_inventory = StringIO()
        call_command('reconcile_public_derivatives', 'events', stdout=event_inventory)
        candidates = json.loads(event_inventory.getvalue())['candidates']
        assert event_orphan.name in candidates and historical_poster.name not in candidates
        assert not (event_root / '.quarantine').exists()

        def apply_event_quarantine():
            call_command('reconcile_public_derivatives', 'events', quarantine=True,
                         confirm_environment=event_environment, stdout=StringIO())

        def require_event_cleanup_denial():
            try:
                apply_event_quarantine()
            except CommandError:
                pass
            else:
                raise AssertionError('Unsafe state allowed event cleanup')
            assert event_orphan.read_bytes() == event_orphan_bytes

        hold_file = event_root / '.derivative-holds'
        hold_file.write_text('unresolved\n')
        try:
            require_event_cleanup_denial()
        finally:
            hold_file.unlink()

        staged_backup = historical_poster.with_suffix('.fixture-backup')
        historical_poster.rename(staged_backup)
        try:
            require_event_cleanup_denial()
        finally:
            staged_backup.replace(historical_poster)

        for receiver_fault in (
            {'side_effect': OSError('invented receiver outage')},
            {'side_effect': Conflict('invented invalid acknowledgement')},
            {'return_value': {'sequence': 0, 'target': 0, 'quarantine': False}},
            {'return_value': {'quarantine': True}},
        ):
            with patch.object(derivative_cleanup, 'send', **receiver_fault):
                require_event_cleanup_denial()

        sync_directory = derivative_cleanup.sync_directory

        def interrupt_quarantine(path):
            if path == event_root / '.quarantine':
                raise OSError('invented interruption during quarantine directory sync')
            sync_directory(path)

        with patch.object(derivative_cleanup, 'sync_directory', side_effect=interrupt_quarantine):
            try:
                apply_event_quarantine()
            except OSError as error:
                assert 'invented interruption' in str(error)
            else:
                raise AssertionError('Quarantine continued after filesystem sync failure')
        assert event_orphan.read_bytes() == event_orphan_bytes
        quarantined = event_root / '.quarantine' / event_orphan.name
        assert quarantined.samefile(event_orphan)

        def interrupt_removal(path):
            if path == event_root and not event_orphan.exists():
                raise OSError('invented interruption after removing the serving path')
            sync_directory(path)

        with patch.object(derivative_cleanup, 'sync_directory', side_effect=interrupt_removal):
            for _ in range(2):
                try:
                    apply_event_quarantine()
                except OSError as error:
                    assert 'invented interruption' in str(error)
                else:
                    raise AssertionError('Quarantine reported success before syncing the serving directory')
                assert quarantined.read_bytes() == event_orphan_bytes
        assert not event_orphan.exists() and historical_poster.read_bytes() == poster_bytes
        for _ in range(2):
            apply_event_quarantine()
            assert not event_orphan.exists()

        def restore_event_derivative():
            call_command('reconcile_public_derivatives', 'events', restore=event_orphan.name,
                         confirm_environment=event_environment, stdout=StringIO())

        event_orphan.write_bytes(b'incorrect destination bytes')
        try:
            restore_event_derivative()
        except CommandError as error:
            assert 'different file' in str(error)
        else:
            raise AssertionError('Restore overwrote a conflicting destination')
        assert event_orphan.read_bytes() == b'incorrect destination bytes'
        event_orphan.unlink()

        with patch.object(derivative_cleanup, 'sync_directory',
                          side_effect=OSError('invented interruption during restore directory sync')):
            for _ in range(2):
                try:
                    restore_event_derivative()
                except OSError as error:
                    assert 'invented interruption' in str(error)
                else:
                    raise AssertionError('Restore reported success before syncing the serving directory')
                assert event_orphan.samefile(quarantined)
        with transaction.atomic():
            restore_event_derivative()
            transaction.set_rollback(True)
        assert event_orphan.samefile(quarantined)
        restore_event_derivative()
        assert event_orphan.read_bytes() == event_orphan_bytes
        journal = [json.loads(line) for line in (quarantined.parent / 'journal.jsonl').read_text().splitlines()]
        assert [entry['action'] for entry in journal if entry['name'] == event_orphan.name] == [
            'quarantine-intent', 'quarantine-intent', 'restore-intent', 'restored', 'restored',
        ]
        assert Stream.objects.values_list('sequence', 'digest', 'acknowledged_digest').get(pk=1) == event_history
        public(poster_path, 404)

        second = command(preparer, 'prepare', custody=current['custody'], include_pdf=True, **evidence)['id']
        successor = MagazineRevision.objects.get(pk=second)
        public_detail = successor.snapshot['detail']
        pdf = public_detail['download']
        pdf_url = f"/api/public/v1/edition-assets/{public_detail['id']}/{second}/{pdf['id']}"
        pdf_review = ADMIN + path + second + '/pdf/'
        assert unaffiliated.get(pdf_review).status_code == 403
        preview = authorizer.get(pdf_review)
        assert preview.status_code == 200 and sha256(preview.content).hexdigest() == pdf['sha256']
        assert CANARY.encode().hex().encode() not in preview.content
        assert not any(token in preview.content for token in
                       (b'/Info', b'/Metadata', b'/OpenAction', b'/JavaScript', b'/EmbeddedFiles', b'/Annots'))
        assert pdf['sha256'] != current['downloads']['magazine.pdf']
        public(pdf_url, 404)
        command(authorizer, 'approve', 409, revision=second, snapshot_digest=successor.snapshot_digest)
        command(authorizer, 'approve', 409, revision=second, snapshot_digest='0' * 64, pdf_sha256=pdf['sha256'])
        command(authorizer, 'approve', 409, revision=second, snapshot_digest=successor.snapshot_digest, pdf_sha256='0' * 64)
        with patch('publishing.magazine_source.timezone') as rights_clock:
            rights_clock.now.return_value = successor.rights_until
            command(authorizer, 'approve', 409, revision=second,
                    snapshot_digest=successor.snapshot_digest, pdf_sha256=pdf['sha256'])
        command(authorizer, 'approve', revision=second, snapshot_digest=successor.snapshot_digest, pdf_sha256=pdf['sha256'])

        derivative_dir = derivative_root()
        cleanup_env = os.environ['MUK_PUBLIC_MAGAZINE_ENV']
        (derivative_dir / '.disposable-environment').write_text(cleanup_env)
        orphan = derivative_dir / '-'.join(str(uuid4()) for _ in range(3))
        orphan.write_bytes(b'invented orphan')
        held_derivative = derivative_dir / '-'.join(str(uuid4()) for _ in range(3))
        held_derivative.write_bytes(b'invented explicit hold')
        (derivative_dir / '.derivative-holds').write_text(held_derivative.name + '\n')
        inventory = StringIO()
        call_command('reconcile_public_derivatives', 'magazine', stdout=inventory)
        assert json.loads(inventory.getvalue())['candidates'] == [orphan.name]
        assert orphan.exists()

        def quarantine_derivatives():
            try:
                output = StringIO()
                call_command('reconcile_public_derivatives', 'magazine', quarantine=True,
                             confirm_environment=cleanup_env, stdout=output)
                return json.loads(output.getvalue())
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=1) as pool:
            cleanup = pool.submit(quarantine_derivatives)
            command(release, 'release', revision=second)
            assert cleanup.result(timeout=10)['candidates'] == [orphan.name]
        assert not orphan.exists() and derivative_path(successor.snapshot, 'download').is_file()
        assert held_derivative.read_bytes() == b'invented explicit hold'
        restored = StringIO()
        call_command('reconcile_public_derivatives', 'magazine', restore=orphan.name,
                     confirm_environment=cleanup_env, stdout=restored)
        assert orphan.read_bytes() == b'invented orphan'
        quarantine_derivatives()
        assert not orphan.exists()

        assert synchronize(magazine_key, MAGAZINE)
        public(old_asset, 404)
        assert release.get(magazine_probe).json()['status'] == 'withdrawal_confirmed'
        new_asset = asset(successor.snapshot['detail'])
        public(new_asset, 200)
        public(f"/api/public/v1/edition-assets/{public_detail['id']}/{second}/{current['custody']}", 404)
        assert public(pdf_url, 200) == preview.content
        public(pdf_url, 416, headers={'Range': 'bytes=0-63'})
        pdf_path = derivative_path(successor.snapshot, 'download')
        saved_pdf = pdf_path.with_suffix('.fixture-backup')
        pdf_path.rename(saved_pdf)
        try:
            pdf_path.write_bytes(b'%PDF-1.4\n' + b'0' * (pdf['bytes'] - 9))
            public(pdf_url, 404)
            assert authorizer.get(pdf_review).status_code == 404
        finally:
            saved_pdf.replace(pdf_path)
        assert public(pdf_url, 200) == preview.content
        assert b'Download PDF' in public('/magazine/' + public_detail['slug'], 200)

        snapshot = Path(os.environ['PUBLIC_WEB_OPER_MAGAZINE_PROJECTION'])
        backup = root / 'pre-withdrawal.sqlite'
        with closing(sqlite3.connect(snapshot)) as source, closing(sqlite3.connect(backup)) as target:
            source.backup(target)
        command(emergency, 'suspend')
        assert synchronize(magazine_key, MAGAZINE)
        public(api, 503)
        command(emergency, 'resume')
        assert synchronize(magazine_key, MAGAZINE)
        public(new_asset, 200)
        start_time = time.monotonic()
        assert synchronize(event_key, EVENTS)
        command(release, 'withdraw', revision=second)
        qualify_withdrawal_gap(magazine_key, MAGAZINE, api, events_api)
        public(new_asset, 404)
        public(api, 404)
        withdrawal_ms = round((time.monotonic() - start_time) * 1000)
        assert withdrawal_ms < 60_000
        compatibility = qualify_older_source(dump, profiles, backup_schema, current['custody'])
        assert synchronize(event_key, EVENTS)
        assert synchronize(magazine_key, MAGAZINE)
        # Hold both streams without a new watermark until their real leases expire.
        expiry_deadline = time.monotonic() + 35
        while any(send(key, {'kind': 'observe'}, profile)['fresh'] for key, profile in profiles):
            assert time.monotonic() < expiry_deadline, 'A receiver extended a lease without new evidence'
            time.sleep(.25)
        public(events_api, 503)
        public(api, 503)
        for key, profile in profiles:
            assert synchronize(key, profile)
        assert json.loads(public(events_api, 200))['events'] == []
        public(api, 404)
        checkpoint('older_source_rejected_and_leases_reconciled',
                   disposable_clone_rehearsal=compatibility,
                   event_withdrawal_ms=event_withdrawal_ms, withdrawal_ms=withdrawal_ms)

    shutil.copyfile(event_backup, event_snapshot)
    shutil.copyfile(backup, snapshot)
    public(events_api, 503)
    public(api, 503)
    with ExitStack() as processes:
        for key, profile in profiles:
            processes.callback(stop_receiver, start(profile, key))
        assert synchronize(event_key, EVENTS)
        assert synchronize(magazine_key, MAGAZINE)
        assert json.loads(public(events_api, 200))['events'] == []
        public(api, 404)
        public(new_asset, 404)
        public(pdf_url, 404)
        third = command(preparer, 'prepare', custody=current['custody'], **evidence)['id']
        candidate = MagazineRevision.objects.get(pk=third)
        command(authorizer, 'approve', revision=third, snapshot_digest=candidate.snapshot_digest)
        command(release, 'release', revision=third)
        assert synchronize(magazine_key, MAGAZINE)
        corrupted = asset(candidate.snapshot['detail'])
        public(corrupted, 200)
        cover_path(candidate.snapshot).write_bytes(b'corrupted public derivative')
        public(corrupted, 404)
        assert synchronize(magazine_key, MAGAZINE)
        public(api, 404)
        assert json.loads(public(events_api, 200))['events'] == []
        fourth = command(preparer, 'prepare', custody=current['custody'], **evidence)['id']
        candidate = MagazineRevision.objects.get(pk=fourth)
        command(authorizer, 'approve', revision=fourth, snapshot_digest=candidate.snapshot_digest)
        command(release, 'release', revision=fourth)
        assert synchronize(magazine_key, MAGAZINE)
        public(api, 200)
        approval_user.user_permissions.remove(permission)
        approval_user.user_permissions.add(permission)
        assert synchronize(magazine_key, MAGAZINE)
        public(api, 404)

        params = {'stream': 'magazine', 'q': 'nuit du'}
        queue = release.get(workspace, params).json()
        assert {row['source_id'] for row in queue['rows']} == {issue}
        history = {rejected}
        for index in range(25):
            identifier = command(preparer, 'prepare', custody=current['custody'], **evidence)['id']
            new_revision = MagazineRevision.objects.get(pk=identifier)
            if index == 0:
                assert release.get(workspace, params).json()['rows'] == []
            command(authorizer, 'reject', revision=identifier, snapshot_digest=new_revision.snapshot_digest)
            history.add(identifier)
        for page, expected_count in ((1, 25), (2, 1)):
            with CaptureQueriesContext(connection) as queries:
                response = release.get(workspace, {**params, 'status': 'rejected', 'page': page})
            assert response.status_code == 200 and len(queries) <= 5
            page_data = response.json()
            assert len(page_data['rows']) == expected_count and page_data['has_next'] == (page == 1)
            assert all(row['source_id'] == issue and row['last_action'] == 'reject' for row in page_data['rows'])
            for row in page_data['rows']:
                history.remove(row['id'])
        assert not history
        assert release.get(workspace).json()['streams']['magazine']['counts']['rejected'] == 26
    checkpoint(
        'complete', complete=True, source_custody_manifest_sha256=revision.source_binding['manifest'],
        public_snapshot_sha256=revision.snapshot_digest, public_cover_sha256=detail['cover']['sha256'],
        lost_acknowledgement_recovery={'events': event_recovery, 'magazine': magazine_recovery},
        both_stream_recovery_faults=['duplicate_batch', 'conflicting_replay', 'future_or_expired_watermark',
                                     'withdrawal_sequence_gap', 'older_postgres_source', 'expired_lease',
                                     'older_projection_with_later_anchor'],
        public_pdf_sha256=pdf['sha256'], public_pdf_withdrawal_verified=True, derivative_quarantine_restore_verified=True,
        event_derivative_quarantine_restore_verified=True, editorial_workbook_browser_verified=True,
        derivative_recovery_faults=['quarantine_link_sync', 'repeated_serving_unlink_sync',
                                    'conflicting_restore_destination', 'repeated_restore_link_sync',
                                    'restore_database_rollback'],
        magazine_busy_command_retries=busy_commands, magazine_history_rows_checked=26,
    )


def login_existing(actor):
    from accounts.models import AccountSecurity

    # The original browser session has done its work. Use a fresh test factor
    # without changing the rendering requester's account generation.
    AccountSecurity.objects.filter(user=actor).delete()
    return login(actor, password=os.environ['MUK_06G_PASSWORD'])
