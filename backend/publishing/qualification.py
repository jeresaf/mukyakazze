"""Run only inside the dedicated Phase 09B hosted PostgreSQL environment."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import timedelta
from urllib.error import HTTPError
from urllib.request import urlopen
from uuid import uuid4
from zoneinfo import ZoneInfo

import pyotp
from django.conf import settings
from django.contrib.auth.models import Permission
from django.contrib.sessions.models import Session
from django.core.exceptions import PermissionDenied
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import close_old_connections
from django.test import Client
from django.utils import timezone
from openpyxl import Workbook
from PIL import Image, PngImagePlugin

from accounts.models import AccountSecurity, User
from accounts.strong_auth import seal
from catalog.models import Area, Category, City, Country, MediaAsset, Promoter, Venue
from events.models import Occurrence
from events.workbooks import HEADERS
from publishing import service
from publishing.models import Outbox, Stream, Subject
from publishing.transport import export, send, synchronize
from publishing.wire import canonical, key_bytes, sign

ADMIN = '/api/v1/admin/'
PUBLIC = 'http://127.0.0.1:3191'
ROOT = Path(__file__).resolve().parents[2]
PASSWORD = 'Disposable-Phase09B-Synthetic-Password!'
CANARY = 'PHASE09B_PRIVATE_CANARY'
KAMPALA = ZoneInfo('Africa/Kampala')


def post(client, route, payload, expected, method='post'):
    response = getattr(client, method)(ADMIN + route, payload, content_type='application/json',
                                       HTTP_X_CSRFTOKEN=client.cookies['csrftoken'].value)
    assert response.status_code == expected, (route, response.status_code, response.content[:500])
    return response.json()


def user(role, *permissions):
    actor = User.objects.create_user(role + '@example.test', PASSWORD)
    for value in permissions:
        app, code = value.split('.')
        actor.user_permissions.add(Permission.objects.get(content_type__app_label=app, codename=code))
    return actor


def login(actor, *, password=PASSWORD):
    client = Client(enforce_csrf_checks=True, HTTP_HOST='127.0.0.1')
    seed = pyotp.random_base32()
    AccountSecurity.objects.create(user=actor, factor=seal(actor.pk, seed))
    client.get(ADMIN + 'auth/session/')
    post(client, 'auth/login/', {'email': actor.email, 'password': password}, 202)
    otp = pyotp.TOTP(seed)
    post(client, 'auth/challenge/', {'code': otp.now()}, 200)
    next_step = AccountSecurity.objects.get(user=actor).last_step + 1
    post(client, 'auth/step-up/', {'password': password, 'code': otp.at(next_step * 30)}, 200)
    return client


def command(client, pk, action, expected=200, **fields):
    return post(client, f'public-events/{pk}/',
                {'action': action, 'request_id': str(uuid4()), 'reason': 'Disposable public review', **fields}, expected)


def prepare(client, pk, with_image=True, **overrides):
    preview = client.get(ADMIN + f'public-events/{pk}/').json()['preview']
    return command(client, pk, 'prepare', **{
        'source_digest': preview['source_digest'], 'image': with_image,
        'review': {'rights': 'Invented poster review', 'privacy': 'Invented copy review'}, **overrides,
    })


def check(path, status):
    try:
        response = urlopen(PUBLIC + path, timeout=5)
    except HTTPError as exc:
        response = exc
    with response:
        assert response.status == status, (path, response.status, status)
        content = response.read()
        assert CANARY.encode() not in content
        return content


def start_receiver(bootstrap=False, expect_failure=False):
    env = {key: value for key, value in os.environ.items() if key.startswith('PUBLIC_WEB_OPER_') or key in ('PATH', 'HOME')}
    env['PUBLIC_WEB_OPER_BOOTSTRAP'] = '1' if bootstrap else '0'
    child = subprocess.Popen(['node', '--experimental-strip-types', 'operational/receive.ts'],
                             cwd=ROOT / 'apps/public-web', env=env)
    if expect_failure:
        assert child.wait(timeout=10) != 0
        return child
    try:
        for _ in range(30):
            if child.poll() is not None:
                raise AssertionError('Operational receiver exited during startup')
            try:
                send(key_bytes(), {'kind': 'status'})
                return child
            except OSError:
                time.sleep(.25)
        raise AssertionError('Operational receiver failed readiness')
    except BaseException:
        stop_receiver(child)
        raise


def stop_receiver(child):
    if child.poll() is None:
        child.terminate()
        child.wait(timeout=10)


def run():
    assert settings.EVENT_PUBLICATION and settings.DATABASES['default']['NAME'] == 'phase09b_ci'
    assert Occurrence.objects.filter(event__title='Historical Phase 09B migration fixture', status='DRAFT').exists()
    assert not Subject.objects.exists()
    registrar = user('registrar', 'events.view_occurrence', 'events.add_occurrence', 'events.change_occurrence',
                     'events.manage_all_occurrences', service.AUTHORIZE)
    verifier = user('verifier', 'events.view_occurrence', 'events.review_occurrence', service.AUTHORIZE)
    preparer = user('preparer', service.PREPARE)
    authorizer = user('authorizer', service.AUTHORIZE, service.RELEASE)
    publisher = user('publisher', service.RELEASE)
    backup_publisher = user('second-publisher', service.RELEASE)
    race_publisher = user('race-publisher', service.RELEASE)
    collector, review, prep, approval, release = map(login, [registrar, verifier, preparer, authorizer, publisher])
    fresh, race = map(login, [backup_publisher, race_publisher])
    category = Category.objects.create(code='SYNTHETIC_09B', label='Invented stage', colour='#123ABC')
    country = Country.objects.create(name='Invented country')
    city = City.objects.create(name='Invented city', country=country)
    area = Area.objects.create(name='Invented locality', city=city)
    venue = Venue.objects.create(name='Invented hall', area=area, contact_phone=CANARY)
    promoter = Promoter.objects.create(name='Invented organizer', contact_name=CANARY)
    raw = io.BytesIO()
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text('private', CANARY)
    Image.new('RGB', (4, 6), (40, 100, 150)).save(raw, 'PNG', pnginfo=metadata)
    poster = MediaAsset.objects.create(name='Invented poster', kind='poster', mime_type='image/png',
                                      width=4, height=6, size_bytes=len(raw.getvalue()), content=raw.getvalue(),
                                      sha256=hashlib.sha256(raw.getvalue()).hexdigest(), alt_text='Invented blue stage')
    day = timezone.localdate() + timedelta(days=3)
    start = f'{day + timedelta(days=1)}T01:15:00+03:00'
    end = f'{day + timedelta(days=1)}T02:30:00+03:00'
    created = post(collector, 'events/', {
        'title': 'Invented overnight performance', 'description': 'A reviewed fictional performance.',
        'category_id': str(category.pk), 'venue_id': str(venue.pk), 'promoter_id': str(promoter.pk),
        'poster_id': str(poster.pk), 'starts_at': start, 'ends_at': end, 'editorial_date': str(day),
        'source': CANARY, 'notes': CANARY, 'price_type': 'PAID', 'amount_ugx': 22000,
        'price_note': CANARY, 'ticket_url': 'https://example.test/' + CANARY,
    }, 201)
    pk = created['id']
    priced = post(collector, f'events/{pk}/ticket-tiers/', {'expected_version': created['version'], 'tiers': [
        {'tier': 'Balcony', 'kind': 'PAID', 'amount_ugx': 18000, 'note': CANARY},
    ]}, 200, 'put')
    repeat = post(collector, f'events/{pk}/repeat/', {
        'expected_version': priced['version'], 'dates': [str(day + timedelta(days=7))],
    }, 201)
    sibling = repeat['created_ids'][0]
    office = f'events/{pk}/actions/'

    def verify(event_id, version):
        route = f'events/{event_id}/actions/'
        submitted = post(collector, route, {'action': 'submit', 'expected_version': version}, 200)
        pending = post(review, route, {'action': 'review', 'expected_version': submitted['version'], 'reason': 'Fictional review'}, 200)
        return post(review, route, {'action': 'verify', 'expected_version': pending['version'],
                                   'reason': 'Fictional verification', 'method': 'Fixture', 'evidence': CANARY}, 200)

    verified = verify(pk, repeat['source']['version'])
    verify(sibling, 1)
    receiver = start_receiver(bootstrap=True)
    try:
        assert synchronize(key_bytes())
        assert not json.loads(check('/api/public/v1/events', 200))['events']
        prepare(prep, pk, source_digest='0' * 64, expected=409)
        first = prepare(prep, pk)['id']
        command(release, pk, 'release', 409, revision=first)
        command(prep, pk, 'submit', revision=first)
        command(collector, pk, 'approve', 403, revision=first)
        command(review, pk, 'approve', 403, revision=first)
        command(approval, pk, 'approve', revision=first)
        command(approval, pk, 'release', 409, revision=first)
        assert synchronize(key_bytes())
        assert not json.loads(check('/api/public/v1/events', 200))['events']
        release_command = {'action': 'release', 'request_id': str(uuid4()), 'reason': 'Confirmed invented release', 'revision': first}
        assert post(release, f'public-events/{pk}/', release_command, 200)['state'] == 'release'
        assert post(release, f'public-events/{pk}/', release_command, 200)['state'] == 'release'
        assert Outbox.objects.count() == 1
        watermark, entries = export(send(key_bytes(), {'kind': 'status'}))
        replay = canonical({'watermark': watermark, 'entries': entries})
        send(key_bytes(), {'kind': 'batch', 'reconcile': True,
                          'message': {'body': replay.decode(), 'mac': sign(key_bytes(), '09B batch', replay)}})
        assert Stream.objects.get(pk=1).acknowledged == 0
        assert synchronize(key_bytes())
        events = json.loads(check('/api/public/v1/events', 200))['events']
        assert len(events) == 1 and events[0]['price'] == {'kind': 'from', 'amount': 18000}
        event = events[0]
        url = '/events/' + event['slug']
        api_url = '/api/public/v1' + url
        old_image = event['asset']['src']
        png = check(old_image, 200)
        assert (Image.open(io.BytesIO(png)).size == (4, 6) and poster.sha256 != hashlib.sha256(png).hexdigest()
                and old_image.endswith(hashlib.sha256(png).hexdigest()))
        raw_public = check(api_url, 200)
        assert all(value.encode() not in raw_public for value in (pk, sibling, str(venue.pk), str(poster.pk)))
        cookie = release.cookies['sessionid'].value
        browser_env = {key: value for key, value in os.environ.items()
                       if key in ('PATH', 'HOME', 'PLAYWRIGHT_BROWSERS_PATH')}
        browser_env.update({'PHASE09B_TEST_SLUG': event['slug'], 'PHASE09B_TEST_OCCURRENCE': pk,
                            'PHASE09B_TEST_SESSION': base64.b64encode(cookie.encode()).decode()})
        subprocess.run(['node', 'operational/browser.mjs'], cwd=ROOT / 'apps/public-web', env=browser_env, check=True, timeout=90)
        image_file = Path(os.environ['MUK_EVENT_PUBLICATION_IMAGES']) / (old_image.split('/')[-1] + '.png')
        image_file.chmod(0o600)
        image_file.write_bytes(png[:-1] + bytes([png[-1] ^ 1]))
        check(old_image, 404)
        image_file.write_bytes(png)
        image_file.chmod(0o400)
        check(old_image, 200)

        second = prepare(prep, pk)['id']
        command(prep, pk, 'submit', revision=second)
        command(approval, pk, 'approve', revision=second)
        command(release, pk, 'release', revision=second)
        assert synchronize(key_bytes())
        check(old_image, 404)
        new_image = json.loads(check(api_url, 200))['event']['asset']['src']
        check(new_image, 200)
        frozen = Path(os.environ['PUBLIC_WEB_OPER_PROJECTION']).with_suffix('.before-withdrawal')
        with closing(sqlite3.connect(os.environ['PUBLIC_WEB_OPER_PROJECTION'])) as current, closing(sqlite3.connect(frozen)) as saved:
            current.backup(saved)

        # A queued request with a session deleted after the principal was read
        # must fail the transaction-level recheck.
        class InFlight:
            user = publisher
            session = release.session
        Session.objects.filter(session_key=cookie).delete()
        try:
            service.command(InFlight(), pk, {'action': 'withdraw', 'request_id': uuid4(), 'reason': 'Stale session',
                                             'revision': second})
        except PermissionDenied:
            pass
        else:
            raise AssertionError('Revoked session reached publication authority')
        withdrawn = time.monotonic()
        command(fresh, pk, 'withdraw', revision=second)
        assert synchronize(key_bytes())
        check(url, 404)
        check(new_image, 404)
        withdrawal_ms = round((time.monotonic() - withdrawn) * 1000)
        assert withdrawal_ms < 60_000
        print(f'Phase 09B event and image withdrawal confirmed in {withdrawal_ms} ms.', flush=True)
        stop_receiver(receiver)
        os.replace(frozen, os.environ['PUBLIC_WEB_OPER_PROJECTION'])
        check(api_url, 503)
        receiver = start_receiver()
        assert synchronize(key_bytes())
        check(api_url, 404)
        check(new_image, 404)

        sibling_id = prepare(prep, sibling, with_image=False)['id']
        command(prep, sibling, 'submit', revision=sibling_id)
        command(approval, sibling, 'approve', revision=sibling_id)
        command(fresh, sibling, 'release', revision=sibling_id)
        assert synchronize(key_bytes())
        independent = json.loads(check('/api/public/v1/events', 200))['events'][0]
        assert independent['id'] != event['id']
        sibling_url = '/api/public/v1/events/' + independent['slug']
        replacement = prepare(prep, sibling, with_image=False)['id']
        command(prep, sibling, 'submit', revision=replacement)
        command(approval, sibling, 'approve', revision=replacement)

        def competing(client, action, revision):
            close_old_connections()
            try:
                response = client.post(ADMIN + f'public-events/{sibling}/', {
                    'action': action, 'reason': 'Competing synthetic operation', 'request_id': str(uuid4()),
                    'revision': revision,
                }, content_type='application/json', HTTP_X_CSRFTOKEN=client.cookies['csrftoken'].value)
                return response.status_code
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = [pool.submit(competing, race, 'release', replacement),
                        pool.submit(competing, fresh, 'withdraw', sibling_id)]
            assert sorted(future.result() for future in outcomes) == [200, 409]
        if not Subject.objects.get(occurrence_id=sibling).active_id:
            replacement = prepare(prep, sibling, with_image=False)['id']
            command(prep, sibling, 'submit', revision=replacement)
            command(approval, sibling, 'approve', revision=replacement)
            command(fresh, sibling, 'release', revision=replacement)
        assert synchronize(key_bytes())
        check(sibling_url, 200)
        # Shared catalog invalidation without an occurrence version change.
        version = Occurrence.objects.get(pk=sibling).version
        Category.objects.filter(pk=category.pk).update(label='Changed shared category', version=category.version + 1)
        assert Occurrence.objects.get(pk=sibling).version == version
        assert synchronize(key_bytes())
        check(sibling_url, 404)

        cancelled = prepare(prep, pk, with_image=False)['id']
        command(prep, pk, 'submit', revision=cancelled)
        command(approval, pk, 'approve', revision=cancelled)
        command(fresh, pk, 'release', revision=cancelled)
        assert synchronize(key_bytes())
        post(review, office, {'action': 'cancel', 'expected_version': verified['version'], 'reason': 'Synthetic cancellation'}, 200)
        assert synchronize(key_bytes())
        check(api_url, 404)

        active = prepare(prep, sibling, with_image=False)['id']
        command(prep, sibling, 'submit', revision=active)
        command(approval, sibling, 'approve', revision=active)
        command(fresh, sibling, 'release', revision=active)
        assert synchronize(key_bytes())
        check(sibling_url, 200)
        permission = Permission.objects.get(content_type__app_label='publishing', codename='authorize_event')
        authorizer.user_permissions.remove(permission)
        authorizer.user_permissions.add(permission)
        assert synchronize(key_bytes())
        check(sibling_url, 404)

        stale = prepare(prep, sibling, with_image=False)['id']
        command(prep, sibling, 'submit', revision=stale)
        command(approval, sibling, 'approve', revision=stale)
        Venue.objects.filter(pk=venue.pk).update(version=venue.version + 1)
        command(fresh, sibling, 'release', 409, revision=stale)
        assert synchronize(key_bytes())
        check(sibling_url, 404)

        # An actual two-step legacy import stays private and unverified.
        book = Workbook()
        book.active.title = 'Events'
        book.active.append(HEADERS)
        book.active.append(['legacy', 'Invented import draft', 'Changed shared category', str(day), '18:00', '19:00',
                            venue.name, area.name, None, '', '', '', CANARY, '', 'VERIFIED', '', '', '', '', '', '', '', CANARY])
        buffer = io.BytesIO()
        book.save(buffer)
        contents = buffer.getvalue()
        def upload(**values):
            return collector.post(ADMIN + 'events/workbook/import/',
                                  {**values, 'file': SimpleUploadedFile('invented.xlsx', contents)},
                                  HTTP_X_CSRFTOKEN=collector.cookies['csrftoken'].value)
        preview = upload(mode='preview')
        assert preview.status_code == 200 and preview.json()['can_commit'], preview.content[:500]
        committed = upload(mode='commit', token=preview.json()['token'], confirm='yes')
        assert committed.status_code == 201, committed.content[:500]
        assert Occurrence.objects.get(pk=committed.json()['ids'][0]).status == 'DRAFT'
        assert synchronize(key_bytes())
        assert not json.loads(check('/api/public/v1/events', 200))['events']
        assert Stream.objects.get(pk=1).acknowledged == Outbox.objects.count()
        stop_receiver(receiver)
        time.sleep(30.1)
        check('/api/public/v1/events', 503)
        receiver = start_receiver()
        assert synchronize(key_bytes())
        check('/api/public/v1/events', 200)
        stop_receiver(receiver)
        anchor = Path(os.environ['PUBLIC_WEB_OPER_ANCHOR'])
        anchor.rename(anchor.with_suffix('.missing'))
        check(api_url, 503)
        start_receiver(expect_failure=True)
        print('Phase 09B genuine Django and operational browser lifecycle passed, including recovery and private-data checks.')
    finally:
        stop_receiver(receiver)
