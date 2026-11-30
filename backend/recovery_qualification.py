"""Synthetic PostgreSQL logical backup/restore rehearsal; never run on real data."""
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time

SOURCE = 'muk_recovery_ci'
TARGET = 'muk_recovery_restored_ci'
BASE = '/api/v1/admin/'
EMAIL = 'recovery-editor@example.test'


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def guard(database):
    require(os.environ.get('GITHUB_ACTIONS') == 'true'
            and os.environ.get('RECOVERY_DISPOSABLE') == 'yes'
            and os.environ.get('DJANGO_DEBUG') == '1'
            and os.environ.get('POSTGRES_HOST') == '127.0.0.1'
            and os.environ.get('POSTGRES_USER') == SOURCE
            and os.environ.get('POSTGRES_DB') == database,
            'Refusing execution outside disposable recovery CI')


def setup(database):
    guard(database)
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
    import django
    django.setup()
    from django.db import connection
    with connection.cursor() as cursor:
        cursor.execute('SELECT current_database()')
        require(cursor.fetchone()[0] == database, 'Unexpected database')


def login(password):
    from django.test import Client
    client = Client(enforce_csrf_checks=True, HTTP_HOST='127.0.0.1')
    token = client.get(BASE+'auth/session/').json()['csrf_token']
    response = client.post(BASE+'auth/login/', {'email': EMAIL, 'password': password},
                           content_type='application/json', HTTP_X_CSRFTOKEN=token)
    require(response.status_code == 200, 'Synthetic login failed')
    return client


def seed(password):
    from datetime import date, datetime, timezone
    from django.contrib.auth.models import Group
    from accounts.models import User, AuditEvent
    from accounts.services import provision_roles
    from catalog.models import Category, Country, City, Area, Venue, MediaAsset, Sponsor
    from events.models import Event, Occurrence, Price, Verification, EventAttachment
    from editorial.models import Issue, IssueEvent, ComingUp
    from PIL import Image
    require(not any(m.objects.exists() for m in (User, Event, Issue, AuditEvent, MediaAsset)),
            'Source must be fresh; no records may be replaced')
    provision_roles()
    editor = User.objects.create_user(EMAIL, password, display_name='Synthetic editor')
    editor.groups.add(Group.objects.get(name='Editor'))
    reviewer = User.objects.create_user('recovery-reviewer@example.test')
    reviewer.groups.add(Group.objects.get(name='Verifier'))
    category = Category.objects.get(code='MUSIC')
    country = Country.objects.create(name='Recovery fixture country')
    city = City.objects.create(name='Recovery fixture city', country=country)
    area = Area.objects.create(name='Recovery fixture area', city=city)
    venue = Venue.objects.create(name='Recovery fixture venue', area=area)
    sponsor = Sponsor.objects.create(name='Recovery fixture sponsor')
    buf = io.BytesIO(); Image.new('RGB', (12, 8), 'yellow').save(buf, format='PNG')
    binary = buf.getvalue()
    asset = MediaAsset.objects.create(name='Recovery fixture photo', kind='photo', mime_type='image/png',
              width=12, height=8, size_bytes=len(binary), sha256=hashlib.sha256(binary).hexdigest(),
              content=binary, created_by=editor)
    day = date(2027, 1, 1)
    event = Event.objects.create(title='Recovery fixture event', category=category, created_by=editor)
    row = Occurrence.objects.create(event=event, venue=venue, editorial_date=day,
           starts_at=datetime(2027, 1, 1, 18, tzinfo=timezone.utc), status='VERIFIED',
           submitted_by=editor, source='Synthetic fixture', version=4)
    Price.objects.create(occurrence=row, kind='PAID', amount_ugx=25000)
    EventAttachment.objects.create(occurrence=row, asset=asset, position=1)
    for version, action, actor in [(2,'submit',editor),(3,'review',reviewer),(4,'verify',reviewer)]:
        Verification.objects.create(occurrence=row, actor=actor, action=action, reason='Synthetic fixture', version=version)
    AuditEvent.objects.create(actor=reviewer, action='event_verify', target_id=row.pk, details={'version':4})
    issue = Issue.objects.create(number=1, week_start=day, grid_day=day, created_by=editor,
                                 cover_photo=asset, sponsor=sponsor)
    IssueEvent.objects.create(issue=issue, occurrence=row, occurrence_version=4, rank=1, why_go='Synthetic pick')
    ComingUp.objects.create(issue=issue, date=day, name='Synthetic teaser', place=venue.name,
                            category=category, source='Synthetic fixture', position=1)
    client = login(password)
    require(client.get(BASE+'events/').json()['count'] == 1, 'Seed API check failed')
    return client.cookies['sessionid'].value


def canonical_check(cursor, table, definition):
    from psycopg import sql

    cursor.execute(sql.SQL('CREATE TEMP TABLE recovery_check (LIKE public.{}) ON COMMIT DROP').format(sql.Identifier(table)))
    cursor.execute(sql.SQL('ALTER TABLE recovery_check ADD CONSTRAINT recovery_probe {}').format(sql.SQL(definition)))
    cursor.execute("SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conrelid='pg_temp.recovery_check'::regclass AND conname='recovery_probe'")
    parsed = cursor.fetchone()[0]
    cursor.execute('DROP TABLE pg_temp.recovery_check')
    return parsed


def snapshot(database):
    import psycopg
    from psycopg import sql
    result = {}
    with psycopg.connect(dbname=database, host='127.0.0.1', user=SOURCE,
                         password=os.environ['POSTGRES_PASSWORD']) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename")
            tables = [row[0] for row in cur.fetchall()]
            for table in tables:
                cur.execute(sql.SQL('SELECT to_jsonb(t)::text FROM public.{} t ORDER BY to_jsonb(t)::text COLLATE "C"').format(sql.Identifier(table)))
                digest = hashlib.sha256(); count = 0
                for (row,) in cur:
                    digest.update(row.encode('utf-8') + b'\n'); count += 1
                result[table] = [count, digest.hexdigest()]
            # Inspect the exact sequence state, including is_called. The view's
            # nullable last_value alone does not establish the next issued ID.
            cur.execute("SELECT sequencename, data_type::text, start_value, min_value, max_value, increment_by, cycle, cache_size FROM pg_sequences WHERE schemaname='public' ORDER BY sequencename")
            sequences = []
            for definition in cur.fetchall():
                cur.execute(sql.SQL('SELECT last_value, is_called FROM public.{}').format(sql.Identifier(definition[0])))
                sequences.append((*definition, *cur.fetchone()))
            cur.execute("""
                SELECT listing.tablename, listing.indexname, listing.indexdef, pg_get_expr(idx.indpred, idx.indrelid)
                FROM pg_indexes listing
                JOIN pg_namespace ns ON ns.nspname = listing.schemaname
                JOIN pg_class idxclass ON idxclass.relnamespace = ns.oid AND idxclass.relname = listing.indexname
                JOIN pg_index idx ON idx.indexrelid = idxclass.oid
                WHERE listing.schemaname = 'public' ORDER BY listing.tablename, listing.indexname
            """)
            indexes = []
            for table, name, definition, predicate in cur.fetchall():
                if predicate is not None:
                    suffix = ' WHERE ' + predicate
                    require(definition.endswith(suffix), 'Cannot identify the partial index predicate')
                    # Compare PostgreSQL's canonical predicate after reparsing
                    # against the same column types. The index prefix stays exact.
                    definition = definition.removesuffix(suffix) + ' WHERE ' + canonical_check(
                        cur, table, 'CHECK (' + predicate + ')')
                indexes.append((table, name, definition))
            cur.execute("SELECT tgrelid::regclass::text, tgname, pg_get_triggerdef(oid) FROM pg_trigger WHERE NOT tgisinternal ORDER BY 1,2")
            triggers = cur.fetchall()
            cur.execute("SELECT conrelid::regclass::text, conname, pg_get_constraintdef(oid), contype, convalidated FROM pg_constraint WHERE connamespace='public'::regnamespace ORDER BY 1,2")
            constraints = []
            for table, name, definition, kind, validated in cur.fetchall():
                # Compare CHECK definitions after PostgreSQL itself reparses them
                # against the identical column types. No textual cast stripping,
                # allowlist of differences, or changes to restored constraints.
                if kind == 'c':
                    definition = canonical_check(cur, table, definition)
                constraints.append((table, name, definition, kind, validated))
    return {'tables': result, 'sequences': sequences, 'indexes': indexes, 'triggers': triggers, 'constraints': constraints}


def snapshot_differences(expected, actual):
    """Report object identities only; no row contents or credential hashes."""
    differences = {}
    for section in sorted(set(expected) | set(actual)):
        left, right = expected.get(section), actual.get(section)
        if left == right:
            continue
        if section == 'tables' and isinstance(left, dict) and isinstance(right, dict):
            a, b = left, right
        elif section in ('sequences', 'indexes', 'triggers', 'constraints'):
            width = 1 if section == 'sequences' else 2
            a = {tuple(row[:width]): row for row in (left or [])}
            b = {tuple(row[:width]): row for row in (right or [])}
        else:
            differences[section] = {'mismatch': True}
            continue
        def names(keys):
            return [list(key) if isinstance(key, tuple) else key for key in sorted(keys)]
        differences[section] = {
            'source_objects': len(a), 'restored_objects': len(b),
            'missing': names(a.keys() - b.keys()),
            'unexpected': names(b.keys() - a.keys()),
            'different': names(key for key in a.keys() & b.keys() if a[key] != b[key]),
        }
    return differences


def verify_check_constraints():
    """Exercise both legal and illegal states without retaining probe writes."""
    from django.db import IntegrityError, transaction
    from catalog.models import MediaAsset
    from events.models import Occurrence, Price

    def probe(model, constraint, values, valid):
        try:
            with transaction.atomic():
                require(model.objects.update(**values) == 1, 'Unexpected fixture size')
                transaction.set_rollback(True)
        except IntegrityError as exc:
            require(not valid and exc.__cause__.diag.constraint_name == constraint,
                    f'Unexpected rejection for {constraint}')
        else:
            require(valid, f'Invalid value accepted by {constraint}')

    for kind in ('poster', 'cover', 'logo', 'photo', 'invalid'):
        probe(MediaAsset, 'catalog_media_kind_valid', {'kind':kind}, kind != 'invalid')
    for mime in ('image/png', 'image/jpeg', 'text/plain'):
        probe(MediaAsset, 'catalog_media_mime_valid', {'mime_type':mime}, mime != 'text/plain')
    for status in ('DRAFT','SUBMITTED','UNDER_REVIEW','RETURNED','VERIFIED','REJECTED','INVALID'):
        probe(Occurrence, 'events_occurrence_status_valid', {'status':status}, status != 'INVALID')
    for kind in ('FREE','PAID','UNKNOWN','CONDITIONAL_FREE','INVALID'):
        for amount in (None, 0, 1, 25000):
            valid = ((kind == 'FREE' and amount == 0) or
                     (kind == 'PAID' and amount is not None and amount > 0) or
                     (kind in ('UNKNOWN','CONDITIONAL_FREE') and amount is None))
            probe(Price, 'events_price_amount_valid', {'kind':kind,'amount_ugx':amount}, valid)


def verify_recovery_index():
    from django.db import IntegrityError, transaction
    from django.utils import timezone
    from accounts.models import AccountRecovery, User

    user = User.objects.get(email=EMAIL)
    reviewer = User.objects.exclude(pk=user.pk).get()
    values = dict(user=user, reviewer=reviewer, reviewer_version=reviewer.session_version,
                  version=user.session_version, claimant_digest='0' * 64, expires_at=timezone.now())
    for occupied, duplicate in [('PENDING', 'APPROVED'), ('APPROVED', 'PENDING')]:
        with transaction.atomic():
            AccountRecovery.objects.create(status='CLOSED', **values)
            AccountRecovery.objects.create(status=occupied, **values)
            try:
                with transaction.atomic():
                    AccountRecovery.objects.create(status=duplicate, **values)
            except IntegrityError as exc:
                require(exc.__cause__.diag.constraint_name == 'accounts_one_open_recovery',
                        'Unexpected recovery uniqueness rejection')
            else:
                raise AssertionError('Restored database accepted multiple open recoveries')
            transaction.set_rollback(True)


def verify_restored():
    setup(TARGET)
    from django.contrib.sessions.models import Session
    from django.db import DatabaseError, transaction
    from django.test import Client
    from accounts.models import AuditEvent
    from catalog.models import MediaAsset
    from events.models import Verification, Occurrence
    from editorial.models import Issue
    verify_check_constraints()
    verify_recovery_index()
    old = os.environ['RECOVERY_OLD_SESSION']
    require(Session.objects.filter(session_key=old).exists(), 'Expected backed-up session missing')
    # A restored database must not be exposed until old authentication sessions are revoked.
    Session.objects.all().delete()
    stale = Client(HTTP_HOST='127.0.0.1'); stale.cookies['sessionid'] = old
    require(stale.get(BASE+'auth/session/').json()['user'] is None, 'Old session still valid')
    client = login(os.environ['RECOVERY_TEST_PASSWORD'])
    require(client.get(BASE+'events/').json()['count'] == 1, 'Restored event inaccessible')
    require(client.get(BASE+'issues/').json()['count'] == 1, 'Restored issue inaccessible')
    require(client.get(BASE+'users/').status_code == 403, 'Restored editor role escaped')
    asset = MediaAsset.objects.get(); response = client.get(BASE+f'media/{asset.pk}/content/')
    require(response.status_code == 200 and hashlib.sha256(response.content).hexdigest() == asset.sha256, 'Restored media differs')
    require(Occurrence.objects.get().status == 'VERIFIED' and Issue.objects.get().entries.count() == 1, 'Restored relationships differ')
    for model in (AuditEvent, Verification):
        row = model.objects.first()
        for operation in ('update', 'delete'):
            try:
                with transaction.atomic():
                    qs = model.objects.filter(pk=row.pk)
                    if operation == 'update':
                        qs.update(action='recovery-probe')
                    else:
                        qs.delete()
            except DatabaseError as exc:
                require('append-only' in str(exc), 'Unexpected database guard failure')
            else:
                raise AssertionError('Append-only guard failed after restore')


def main():
    setup(SOURCE)
    from django.db import connections
    password = secrets.token_urlsafe(32)
    old_session = seed(password)
    connections.close_all()
    before = snapshot(SOURCE)
    report = {'source_commit': os.getenv('GITHUB_SHA'), 'qualified': False}
    container = os.environ['RECOVERY_POSTGRES_CONTAINER']
    def pg(*args, **kwargs):
        return subprocess.run(['docker','exec','-i',container,*args], check=True, **kwargs)
    try:
        with tempfile.TemporaryDirectory() as temp:
            backup = Path(temp)/'synthetic.dump'
            started = time.monotonic()
            with backup.open('wb') as f:
                pg('pg_dump','-U',SOURCE,'-Fc','--no-owner','--no-acl',SOURCE,stdout=f)
            report['dump_seconds'] = round(time.monotonic()-started,3)
            report['backup_bytes'] = backup.stat().st_size
            with backup.open('rb') as f:
                digest = hashlib.file_digest(f, 'sha256').hexdigest()
            require(backup.stat().st_size > 0, 'Empty backup')
            # Verify archive readability and checksum before restoring a new database.
            with backup.open('rb') as f:
                pg('pg_restore','--list',stdin=f,stdout=subprocess.DEVNULL)
            with backup.open('rb') as f:
                require(hashlib.file_digest(f,'sha256').hexdigest() == digest, 'Backup checksum mismatch')
            pg('createdb','-U',SOURCE,'-T','template0',TARGET)
            started = time.monotonic()
            with backup.open('rb') as f:
                pg('pg_restore','-U',SOURCE,'--exit-on-error','--single-transaction','--no-owner','--no-acl','-d',TARGET,stdin=f)
            report['restore_seconds'] = round(time.monotonic()-started,3)
            after = snapshot(TARGET)
            report['restore_differences'] = snapshot_differences(before, after)
            require(before == after, 'Restored rows, sequences or schema definitions differ; see object diagnostics')
            report['matched_tables'] = len(before['tables'])
            report['matched_rows'] = sum(v[0] for v in before['tables'].values())
            report['schema_and_sequence_match'] = True
            subprocess.run([sys.executable,__file__,'verify'],check=True,env={**os.environ,
                            'POSTGRES_DB':TARGET,'RECOVERY_TEST_PASSWORD':password,
                            'RECOVERY_OLD_SESSION':old_session})
            source_after = snapshot(SOURCE)
            report['source_differences'] = snapshot_differences(before, source_after)
            require(source_after == before, 'Source changed during recovery rehearsal; see object diagnostics')
            report.update({'restored_api_passed':True,'old_sessions_revoked':True,
                           'append_only_guards_passed':True,'check_constraint_probes_passed':True,
                           'mfa_recovery_index_probed':True,'source_unchanged':True,'qualified':True})
    finally:
        Path('recovery-results.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
        print(json.dumps(report,indent=2),flush=True)


if __name__ == '__main__':
    if sys.argv[1:] == ['verify']:
        verify_restored()
    else:
        require(not sys.argv[1:], 'Invalid arguments')
        main()
