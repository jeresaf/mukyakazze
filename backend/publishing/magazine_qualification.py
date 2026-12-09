"""Hosted integration over the genuine artifacts produced by the Phase 06G harness."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing
from datetime import timedelta
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from django.conf import settings
from django.contrib.auth.models import Permission
from django.contrib.sessions.models import Session
from django.db import close_old_connections, connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from PIL import Image

from accounts.models import User
from editorial.models import IssueEvent
from events.models import Event, Occurrence
from . import magazine, service
from .magazine_source import cover_path
from .magazine_transport import MAGAZINE
from .models import MagazineOutbox, MagazineRevision
from .qualification import ADMIN, PUBLIC, ROOT, login, post, prepare, user
from .qualification import command as event_command
from .qualification import stop_receiver
from .transport import EVENTS, send, synchronize
from .wire import key_bytes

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


def run():
    db = settings.DATABASES['default']
    assert settings.PUBLIC_MAGAZINE and settings.EVENT_PUBLICATION
    assert (db['NAME'], db['USER'], db['HOST'], str(db['PORT'])) == (
        'phase09c_ci', 'phase09c_ci', '127.0.0.1', '5547',
    )
    assert not MagazineOutbox.objects.exists()
    root = Path(os.environ['MUK_06G_FIXTURES'])
    fixture = json.loads((root / 'browser.json').read_text())
    issue, prior, current = fixture['issue'], *fixture['editions']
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
                           'events.change_occurrence', 'events.manage_all_occurrences'))
    verifier = login(user('magazine-event-verifier', 'events.view_occurrence', 'events.review_occurrence'))
    original = IssueEvent.objects.filter(issue_id=issue).order_by('rank', 'pk').first().occurrence
    event = post(collector, 'events/', {
        'title': 'Invented independent performance', 'description': 'A reviewed fictional performance.',
        'category_id': str(original.event.category_id), 'venue_id': str(original.venue_id),
        'starts_at': original.starts_at.isoformat(), 'ends_at': original.ends_at.isoformat(),
        'editorial_date': original.editorial_date.isoformat(), 'source': CANARY, 'notes': CANARY,
        'price_type': 'FREE', 'amount_ugx': 0,
    }, 201)
    path = f'issues/{issue}/public-magazine/'

    def command(client, action, expected=200, **fields):
        return post(client, path, {
            'request_id': str(uuid4()), 'reason': 'Invented public review', 'action': action, **fields,
        }, expected)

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

    occurrence = event['id']
    actions = f'events/{occurrence}/actions/'
    submitted = post(collector, actions, {'action': 'submit', 'expected_version': event['version']}, 200)
    reviewed = post(verifier, actions, {
        'action': 'review', 'expected_version': submitted['version'], 'reason': 'Invented review',
    }, 200)
    post(verifier, actions, {
        'action': 'verify', 'expected_version': reviewed['version'], 'reason': 'Invented verification',
        'method': 'Fixture', 'evidence': CANARY,
    }, 200)
    workspace = ADMIN + 'publication-workspace/'
    previous_count = release.get(workspace).json()['streams']['events']['counts']['preparation']
    scaled_queue = qualify_event_preparation_queue(release, Occurrence.objects.get(pk=occurrence))
    assert release.get(workspace).json()['streams']['events']['counts']['preparation'] == (
        previous_count + scaled_queue['eligible_rows']
    )
    event_id = prepare(preparer, occurrence, with_image=False)['id']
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
        for profile, key in ((EVENTS, event_key), (MAGAZINE, magazine_key)):
            processes.callback(stop_receiver, start(profile, key, boot=True))
            assert synchronize(key, profile)
        assert len(json.loads(public('/api/public/v1/events', 200))['events']) == 1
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
        assert synchronize(magazine_key, MAGAZINE)
        detail = revision.snapshot['detail']
        api = '/api/public/v1/editions/' + detail['slug']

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
                       check=True, timeout=20, env={**os.environ, 'PHASE09C_TEST_SLUG': detail['slug']})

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
        assert unaffiliated.get(workspace).status_code == 403
        for stream in ('events', 'magazine'):
            status = release.get(workspace + f'{stream}/projection/').json()
            assert status['projection'] == 'fresh' and status['recovery'] == 'current' and status['verified_at'], status
        magazine_probe = workspace + f'magazine/{issue}/{first}/public/'
        event_probe = workspace + f'events/{occurrence}/{event_id}/public/'
        assert release.get(magazine_probe).json()['status'] == 'available'
        assert release.get(event_probe).json()['status'] == 'available'
        subprocess.run(['node', 'operational/publication-workspace-browser.mjs'], cwd=ROOT / 'apps/public-web',
                       check=True, timeout=30, env={**os.environ,
                           'PHASE09D_SESSION': release.cookies['sessionid'].value})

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

        event_withdrawal_start = time.monotonic()
        event_command(release, occurrence, 'withdraw', revision=replacement_event)
        assert synchronize(event_key, EVENTS)
        assert release.get(workspace + f'events/{occurrence}/{replacement_event}/public/').json()['status'] == 'withdrawal_confirmed'
        event_withdrawal_ms = round((time.monotonic() - event_withdrawal_start) * 1000)
        assert event_withdrawal_ms < 60_000
        public(api, 200)

        second = command(preparer, 'prepare', custody=current['custody'], **evidence)['id']
        successor = MagazineRevision.objects.get(pk=second)
        command(authorizer, 'approve', revision=second, snapshot_digest=successor.snapshot_digest)
        command(release, 'release', revision=second)
        assert synchronize(magazine_key, MAGAZINE)
        public(old_asset, 404)
        assert release.get(magazine_probe).json()['status'] == 'withdrawal_confirmed'
        new_asset = asset(successor.snapshot['detail'])
        public(new_asset, 200)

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
        command(release, 'withdraw', revision=second)
        assert synchronize(magazine_key, MAGAZINE)
        public(new_asset, 404)
        public(api, 404)
        withdrawal_ms = round((time.monotonic() - start_time) * 1000)
        assert withdrawal_ms < 60_000

    shutil.copyfile(backup, snapshot)
    public(api, 503)
    receiver = start(MAGAZINE, magazine_key)
    try:
        assert synchronize(magazine_key, MAGAZINE)
        public(new_asset, 404)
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
    finally:
        stop_receiver(receiver)
    (root / 'operational-magazine.json').write_text(json.dumps({
        'commit': os.environ['GITHUB_SHA'], 'renderer': os.environ['MUK_06G_IMAGE'],
        'source_custody': current['custody'], 'source_snapshot_sha256': current['snapshot'],
        'source_custody_manifest_sha256': revision.source_binding['manifest'],
        'source_private_artifacts': current['downloads'], 'public_snapshot_sha256': revision.snapshot_digest,
        'public_cover_sha256': detail['cover']['sha256'], 'withdrawal_ms': withdrawal_ms,
        'event_withdrawal_ms': event_withdrawal_ms,
        'administrative_workspace_samples': samples,
    }, indent=2) + '\n')


def login_existing(actor):
    from accounts.models import AccountSecurity

    # The original browser session has done its work. Use a fresh test factor
    # without changing the rendering requester's account generation.
    AccountSecurity.objects.filter(user=actor).delete()
    return login(actor, password=os.environ['MUK_06G_PASSWORD'])
