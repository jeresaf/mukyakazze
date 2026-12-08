"""Generate disposable inputs and independently reconcile the real browser workflow."""
import json
import os
from datetime import date, time
from hashlib import sha256
from pathlib import Path
import sys

from django.conf import settings

ACCOUNT_ROLES = {'admin': 'Administrator', 'editor': 'Editor', 'approver': 'Administrator',
                 'publisher': 'Publisher', 'recipient': None, 'outsider': None}


def fixtures(root):
    from django.contrib.auth.models import Group
    from openpyxl import Workbook
    from PIL import Image, ImageDraw

    from accounts.models import AccountSecurity, User
    from accounts.services import provision_roles
    from accounts.strong_auth import authorize_enrollment
    from catalog.models import Category
    from events.workbooks import HEADERS

    assert not User.objects.exists()
    provision_roles()
    actors = {}
    authorizations = {}
    assert settings.MFA_MODE == 'enforced'
    for name, role in ACCOUNT_ROLES.items():
        actor = User.objects.create_user(f'{name}@magazine.example.test', os.environ['MUK_06G_PASSWORD'])
        if role:
            actor.groups.add(Group.objects.get(name=role))
            state = AccountSecurity.objects.create(user=actor)
            authorizations[name] = authorize_enrollment(actor, state)
        actors[name] = str(actor.pk)
    with open(os.environ['MUK_06G_MFA_FIXTURES'], 'x', encoding='utf-8') as handle:
        json.dump(authorizations, handle)
    categories = dict(Category.objects.filter(is_active=True).values_list('label', 'pk')[:3])
    book = Workbook()
    sheet = book.active
    sheet.title = 'Events'
    sheet.append(HEADERS)
    for index in range(11):
        row = [None] * len(HEADERS)
        row[1:9] = [f'06G Café Noël — program {index + 1:02}', list(categories)[index % len(categories)],
                    date(2026, 12, 11 if index == 0 else 12 + index % 4), time(18 + index % 3), time(22),
                    '06G Assembly Hall', '06G Market', None if index % 2 else index * 1000]
        row[14] = 'Draft'
        sheet.append(row)
    book.save(root / 'magazine-input.xlsx')
    for name, size in [('cover', (640, 960)), ('photo', (780, 220))]:
        image = Image.new('RGBA', size, '#236860')
        draw = ImageDraw.Draw(image)
        draw.ellipse((size[0] // 8, size[1] // 8, size[0] * 7 // 8, size[1] * 7 // 8), fill='#ffe17b')
        draw.line((0, size[1] - 1, size[0] - 1, 0), fill='#fff7df', width=12)
        image.save(root / f'{name}.png')
    (root / 'fixture.json').write_text(json.dumps({'actors': actors, 'category': str(next(iter(categories.values())))}))


def verify(root):
    from accounts.models import AuditEvent
    from editorial.custody import PosixCustody, verify_version
    from editorial.models import ArtifactReference, DistributionEvent, Issue, PublicationVersion, RenderJob
    from events.models import Occurrence

    browser = json.loads((root / 'browser.json').read_text())
    actors = json.loads((root / 'fixture.json').read_text())['actors']
    issue = Issue.objects.get(pk=browser['issue'])
    versions = list(PublicationVersion.objects.filter(publication__issue=issue).order_by('issue_version'))
    assert len(versions) == 2
    old, current = versions
    assert old.state == PublicationVersion.State.SUPERSEDED and current.state == PublicationVersion.State.RELEASED
    assert current.supersedes_id == old.pk and current.decision_id != old.decision_id
    assert str(issue.created_by_id) == actors['editor'] and current.issue_version == issue.version
    rows = Occurrence.objects.filter(event__title__startswith='06G Café Noël')
    assert rows.count() == rows.filter(status='VERIFIED').count() == 11
    assert AuditEvent.objects.filter(action='event_workbook_imported', target_id__in=rows.values('pk')).count() == 11
    evidence = []
    for version, expected in zip(versions, browser['editions'], strict=True):
        custody, job = version.custody, version.custody.job
        assert str(version.pk) == expected['id'] and str(job.pk) == expected['job']
        assert str(custody.pk) == str(job.attempt) == expected['custody']
        assert str(version.decision_id) == str(job.decision_id) == expected['decision']
        assert version.issue_version == job.issue_version == expected['revision']
        assert job.snapshot_sha256 == expected['snapshot'] and job.image_id == os.environ['MUK_06G_IMAGE']
        assert version.manifest_sha256 == expected['manifest'] == custody.manifest_sha256
        assert job.purpose == RenderJob.Purpose.PUBLICATION
        assert AuditEvent.objects.filter(action='render_job_succeeded', target_id=job.pk).count() == 1
        if version.pk == old.pk:
            assert job.state == RenderJob.State.EXPIRED and custody.state == custody.State.WITHDRAWN and custody.held
            assert AuditEvent.objects.filter(action='render_job_custody_withdraw', target_id=job.pk,
                                             actor_id=actors['admin']).count() == 1
        else:
            assert job.state == RenderJob.State.SUCCEEDED and custody.state == custody.State.AVAILABLE
        assert ArtifactReference.objects.filter(purpose='magazine_publication', version=custody, reference_id=version.pk).count() == 1
        assert str(version.decision.actor_id) == actors['approver']
        decisions = dict(version.decisions.values_list('action', 'actor_id'))
        for action, name in {'prepare': 'editor', 'request': 'editor', 'authorize': 'publisher', 'release': 'publisher'}.items():
            assert str(decisions[action]) == actors[name]
            assert AuditEvent.objects.filter(action='magazine_' + action, target_id=version.pk, actor_id=actors[name]).count() == 1
        verify_version(PosixCustody(), custody)
        assert job.page_count == 6
        for filename, digest in expected['downloads'].items():
            path = root / f'{version.issue_version}-{filename}'
            record = job.artifacts.get(name=filename)
            assert sha256(path.read_bytes()).hexdigest() == record.sha256 == digest and path.stat().st_size == record.size
            assert DistributionEvent.objects.filter(grant__version=version, actor_id=actors['recipient'],
                                                    action='stream_started', details__sha256=digest).count() == 1
        assert version.recipients.filter(recipient_id=actors['recipient']).count() == 1
        evidence.append({'revision': version.issue_version, 'pages': job.page_count, 'manifest': custody.manifest_sha256,
                         'bytes': custody.size, 'files': expected['downloads'], 'decisions': sorted(decisions),
                         'job_state': job.state, 'custody_state': custody.state, 'publication_state': version.state})
    assert AuditEvent.objects.filter(action='magazine_supersede', target_id=old.pk).count() == 1
    privileged = [actors[name] for name, role in ACCOUNT_ROLES.items() if role]
    for actor_id in privileged:
        assert AuditEvent.objects.filter(actor_id=actor_id, action='login', details__authentication='mfa').exists()
    for name in ('admin', 'publisher'):
        assert AuditEvent.objects.filter(actor_id=actors[name], action='step_up_verified').exists()
    (root / 'acceptance.json').write_text(json.dumps({'commit': os.environ.get('GITHUB_SHA'),
        'renderer_image': os.environ['MUK_06G_IMAGE'], 'verified_occurrences': 11, 'editions': evidence,
        'privileged_mfa': True, 'sensitive_operation_step_up': True,
        'publication_downloads': sum(len(item['files']) for item in evidence)}, indent=2))


def recovery(root):
    from time import monotonic
    import subprocess
    from tempfile import TemporaryDirectory
    from unittest.mock import patch
    from uuid import uuid4

    import pyotp
    from django.contrib.sessions.models import Session
    from django.db import connection
    from django.test import Client
    from django.utils import timezone

    from accounts.models import AccountRecovery, AccountSecurity, AuditEvent, User
    from accounts.strong_auth import authorize_enrollment, cipher as factor_cipher
    from editorial.custody_backup import pack, restore, verify_restored, versions, verify_storage
    from editorial.models import PublicationVersion
    from editorial.publication import PublicationConflict, change_recipient, transition
    from editorial.render_storage import PosixCustody, RESTORE_MARKER, attempt_path

    actors = json.loads((root / 'fixture.json').read_text())['actors']
    version_id = json.loads((root / 'browser.json').read_text())['editions'][-1]['id']
    version = PublicationVersion.objects.get(pk=version_id)
    grant = version.recipients.get()
    receipt = f'/api/v1/magazine-receipts/{grant.pk}/artifacts/magazine.pdf/'
    publisher = User.objects.get(pk=actors['publisher'])
    custody_root = settings.RENDER_ARTIFACT_ROOT
    settings.ALLOWED_HOSTS = [*settings.ALLOWED_HOSTS, 'testserver']
    settings.DEBUG = True
    cfg = connection.settings_dict
    original = cfg['NAME']
    destination = 'muk_custody_restore_06g_' + uuid4().hex[:10]
    report = {}

    def authenticate_editor():
        user = User.objects.get(pk=actors['editor'])
        state = AccountSecurity.objects.get(user=user)
        client = Client(enforce_csrf_checks=True)
        base = '/api/v1/admin/auth/'
        token = client.get(base + 'session/').json()['csrf_token']

        def write(method, route, payload):
            nonlocal token
            response = getattr(client, method)(base + route, payload, content_type='application/json',
                                               HTTP_X_CSRFTOKEN=token)
            token = response.json().get('csrf_token', token)
            return response

        password = {'email': user.email, 'password': os.environ['MUK_06G_PASSWORD']}
        if state.restore_pending:
            assert write('post', 'login/', password).status_code == 403
            authorization = authorize_enrollment(user, state)
            assert write('post', 'login/', password).json()['stage'] == 'enrollment'
            setup = write('post', 'factor/', {'authorization': authorization})
            assert setup.status_code == 200
            seed = setup.json()['setup_key']
            assert write('put', 'factor/', {'code': pyotp.TOTP(seed).now()}).status_code == 200
        else:
            assert write('post', 'login/', password).json()['stage'] == 'challenge'
            identity, seed = factor_cipher().decrypt(bytes(state.factor)).decode('ascii').split(':', 1)
            assert identity == str(user.pk)
            step = max(state.last_step + 1, int(timezone.now().timestamp()) // 30)
            assert write('post', 'challenge/', {'code': pyotp.TOTP(seed).generate_otp(step)}).status_code == 200
        assert client.get(base + 'session/').json()['security']['strong']
        return client, token

    def replay(current):
        issue_id = current.publication.issue_id
        change_recipient(issue_id, current.pk, publisher, account_id=grant.recipient_id, action='revoke',
                         days=7, request_id=uuid4(), reason='Synthetic journal recipient revocation')
        account = User.objects.get(pk=grant.recipient_id)
        account.session_version += 1
        account.save(update_fields=['session_version'])
        editor, token = authenticate_editor()
        changed = editor.patch(f'/api/v1/admin/issues/{issue_id}/', {'expected_version': current.issue_version,
                              'picks_intro': 'Synthetic journal editorial change'}, content_type='application/json',
                              HTTP_X_CSRFTOKEN=token)
        assert changed.status_code == 200
        transition(issue_id, current.pk, publisher, action='withdraw', request_id=uuid4(),
                   reason='Synthetic journal withdrawal', evidence={})

    with TemporaryDirectory(prefix='recovery-', dir=root.parent) as temp:
        work = Path(temp)
        identity, cipher, corrupted, archive = [work / name for name in ('identity', 'backup.age', 'damaged.age', 'backup.tar')]
        remote = work / 'remote'
        remote.mkdir()
        env = {**os.environ, 'PGDATABASE': original, 'PGUSER': cfg['USER'], 'PGPASSWORD': cfg['PASSWORD'],
               'PGHOST': cfg['HOST'], 'PGPORT': str(cfg['PORT']), 'RCLONE_CONFIG': str(work / 'rclone.conf'),
               'MUK_BACKUP_REMOTE': f'fixture:{remote}'}
        subprocess.run(['age-keygen', '-o', identity], check=True, capture_output=True)
        env['MUK_BACKUP_RECIPIENT'] = subprocess.check_output(['age-keygen', '-y', identity], text=True).strip()
        subprocess.run(['rclone', 'config', 'create', 'fixture', 'local'], env=env, check=True, capture_output=True)
        script = Path(__file__).resolve().parents[1] / 'scripts' / 'backup-encrypted.py'
        started = monotonic()
        output = json.loads(subprocess.check_output([sys.executable, script, 'backup-custody'], env=env))
        subprocess.run([sys.executable, script, 'fetch', output['backup_id'], cipher], env=env, check=True, capture_output=True)
        report['encrypted_backup_fetch_seconds'] = round(monotonic() - started, 3)
        report['encrypted_bytes'] = cipher.stat().st_size
        subprocess.run(['age', '--decrypt', '-i', identity, '-o', archive, cipher], check=True)
        damaged = bytearray(cipher.read_bytes())
        damaged[-10] ^= 1
        corrupted.write_bytes(damaged)
        assert subprocess.run(['age', '--decrypt', '-i', identity, corrupted], capture_output=True).returncode != 0
        report['ciphertext_corruption_rejected'] = True
        before = versions()
        assert len(before) == 2 and Session.objects.exists()
        active_factors = {state.user_id: bytes(state.factor) for state in AccountSecurity.objects.all()}
        assert len(active_factors) == 4 and all(active_factors.values())
        candidate = attempt_path(version.custody.job) / 'page-01.png'
        absent = work / 'withheld.png'
        candidate.rename(absent)
        try:
            try:
                pack(work / 'invalid.tar')
            except (OSError, ValueError):
                assert not (work / 'invalid.tar').exists()
            else:
                raise AssertionError('Incomplete custody pack was accepted')
        finally:
            absent.rename(candidate)
        report['missing_artifact_rejected'] = True
        # Apply the journal events to the primary after the authenticated snapshot.
        replay(version)
        assert PublicationVersion.objects.get(pk=version.pk).state == PublicationVersion.State.WITHDRAWN
        with connection.cursor() as cursor:
            cursor.execute('CREATE DATABASE ' + destination)
        try:
            target = work / 'isolated'
            target.mkdir(mode=0o700)
            settings.RENDER_ARTIFACT_ROOT = str(target)
            os.environ['MUK_CUSTODY_RESTORE'] = 'isolated'
            connection.close()
            cfg['NAME'] = destination
            started = monotonic()
            with patch('editorial.custody_backup.activate_recovery', side_effect=InterruptedError):
                try:
                    restore(archive)
                except InterruptedError:
                    assert (target / RESTORE_MARKER).is_file()
                else:
                    raise AssertionError('Synthetic activation interruption did not occur')
            recovered = verify_restored(archive)
            report['isolated_restore_and_resume_seconds'] = round(monotonic() - started, 3)
            assert recovered['versions'] == 2 and not Session.objects.exists()
            restored = list(AccountSecurity.objects.all())
            assert {row.user_id: bytes(row.factor) for row in restored} == active_factors
            assert all(row.restore_pending and not any((row.recovery_digests, row.pending_factor,
                       row.challenge_digest, row.enrollment_digest)) for row in restored)
            assert not AccountRecovery.objects.exclude(status=AccountRecovery.Status.CLOSED).exists()
            rows = versions()
            assert [(v.pk, v.manifest_sha256, v.size) for v in rows] == [(v.pk, v.manifest_sha256, v.size) for v in before]
            verify_storage(PosixCustody(), rows)
            copy = PublicationVersion.objects.get(pk=version.pk)
            assert copy.quarantined and copy.state == PublicationVersion.State.RELEASED
            recipient = Client()
            recipient.force_login(User.objects.get(pk=grant.recipient_id))
            session = recipient.session
            session['account_version'] = grant.session_version
            session.save()
            assert recipient.get(receipt).status_code == 404
            try:
                transition(copy.publication.issue_id, copy.pk, publisher, action='reconcile', request_id=uuid4(),
                           reason='Synthetic incomplete reconciliation', evidence={})
            except PublicationConflict:
                pass
            else:
                raise AssertionError('Incomplete reconciliation was accepted')
            replay(copy)
            copy.refresh_from_db()
            assert copy.quarantined and copy.state == PublicationVersion.State.WITHDRAWN
            assert copy.recipients.get().revoked_at is not None
            assert recipient.get(receipt).status_code == 403
            assert AuditEvent.objects.filter(action='artifact_custody_restored').count() == 1
            assert copy.decisions.filter(action__in=('prepare', 'request', 'authorize', 'release', 'withdraw')).count() == 5
            report.update(restored_versions=2, cleared_sessions=True, preserved_artifact_hashes=True,
                          quarantine_and_interruption_confirmed=True, authentication_state_quarantined=True,
                          post_snapshot_replayed=['withdrawal',
                          'recipient_revocation', 'editorial_approval_change', 'account_session_change'])
        finally:
            connection.close()
            cfg['NAME'] = original
            settings.RENDER_ARTIFACT_ROOT = custody_root
            with connection.cursor() as cursor:
                cursor.execute('DROP DATABASE ' + destination)
    (root / 'recovery.json').write_text(json.dumps(report, indent=2))


if __name__ == '__main__':
    import django

    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
    django.setup()
    action, target = sys.argv[1:]
    database = settings.DATABASES['default']
    identity = (database['NAME'], database['USER'], database['HOST'], str(database['PORT']))
    if os.getenv('MUK_QUALIFY_OPERATIONAL_MAGAZINE') == '1':
        assert os.getenv('GITHUB_ACTIONS') == 'true' and action in {'fixtures', 'verify'}
        assert identity == ('phase09c_ci', 'phase09c_ci', '127.0.0.1', '5547')
    else:
        assert identity == ('muk_06g_ci', 'muk_06g_fixture', '127.0.0.1', '5547')
    assert settings.DEBUG and settings.MAGAZINE_SIMULATION
    {'fixtures': fixtures, 'verify': verify, 'recovery': recovery}[action](Path(target))
