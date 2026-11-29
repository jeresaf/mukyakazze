from hashlib import sha256
from io import BytesIO
import json
from zipfile import ZipFile

import pytest
from django.test import Client
from accounts.models import AuditEvent
from catalog.models import MediaAsset
from test_editorial import BASE, PASSWORD, staff, write, occurrences
from test_magazine_compilation import approved

pytestmark = pytest.mark.django_db


def login(user):
    client = Client(enforce_csrf_checks=True)
    token = client.get(BASE+'auth/session/').json()['csrf_token']
    response = write(client, token, 'post', BASE+'auth/login/', {'email':user.email, 'password':PASSWORD})
    assert response.status_code == 200, response.content
    return client, response.json()['csrf_token']


def request_data(state, **changes):
    return {'expected_version':state['version'], 'fingerprint':state['fingerprint'],
            'decision_id':state['decision_id'], 'format':'bundle', **changes}


def test_authenticated_bundle_matches_snapshot_and_frozen_media(approved):
    editor, approver, issue_id, state, _, cover = approved
    client, token = login(editor)
    second, second_token = login(approver)
    path = BASE+f'issues/{issue_id}/compile/'
    before = AuditEvent.objects.count()
    response = write(client, token, 'post', path, request_data(state, format='snapshot'))
    assert response.status_code == 200, response.content
    snapshot = response.json()
    payloads = []
    for actor, csrf in [(client, token), (second, second_token)]:
        response = write(actor, csrf, 'post', path, request_data(state))
        assert response.status_code == 200 and response.streaming
        assert response['Content-Type'] == 'application/zip'
        assert 'attachment' in response['Content-Disposition'] and 'internal.zip' in response['Content-Disposition']
        assert 'no-store' in response['Cache-Control']
        assert response['X-Snapshot-SHA256'] == snapshot['sha256']
        try:
            payload = b''.join(response.streaming_content)
            assert response['X-Bundle-SHA256'] == sha256(payload).hexdigest()
            payloads.append(payload)
        finally:
            # The Django test client closes exhausted streaming responses while
            # temporarily disconnecting close_old_connections. A second close
            # emits request_finished outside that guard and closes the test DB.
            if not response.closed:
                response.close()
    assert payloads[0] == payloads[1]
    from editorial.layout import read_bundle, render_html
    compiled, assets = read_bundle(BytesIO(payloads[0]), sha256(payloads[0]).hexdigest())
    assert compiled == snapshot
    html = render_html(compiled, assets)
    assert html.count(b'<section class="page') == 5
    assert b'UNVERIFIED EDITORIAL TEASERS' in html
    assert b'PRIVATE_SOURCE_SENTINEL' not in html
    assert html.count(b'data:image/png;base64,') == 2
    response = write(client, token, 'post', path, request_data(state, format='html'))
    assert response.status_code == 200 and not response.streaming
    assert response.content == html
    assert response['Content-Type'].startswith('text/html')
    assert 'attachment' in response['Content-Disposition'] and 'internal.html' in response['Content-Disposition']
    assert response['X-Snapshot-SHA256'] == snapshot['sha256']
    assert response['X-HTML-SHA256'] == sha256(html).hexdigest()
    assert 'no-store' in response['Cache-Control']
    assert 'sandbox' in response['Content-Security-Policy']
    assert response['X-Content-Type-Options'] == 'nosniff'
    with ZipFile(BytesIO(payloads[0])) as archive:
        assert json.loads(archive.read('snapshot.json')) == snapshot
        manifest = json.loads(archive.read('manifest.json'))
        assert len(manifest['assets']) == len(snapshot['snapshot']['media']) == 2
        for asset in manifest['assets']:
            content = archive.read(asset['path'])
            assert content == bytes(MediaAsset.objects.get(pk=asset['id']).content)
            assert sha256(content).hexdigest() == asset['sha256']
    assert AuditEvent.objects.count() == before


def test_bundle_rejects_corrupt_bytes_and_stale_approval(approved):
    editor, _, issue_id, state, _, cover = approved
    client, token = login(editor)
    path = BASE+f'issues/{issue_id}/compile/'
    original = bytes(MediaAsset.objects.get(pk=cover).content)
    MediaAsset.objects.filter(pk=cover).update(content=b'x'*len(original))
    response = write(client, token, 'post', path, request_data(state))
    assert response.status_code == 409 and not response.streaming
    MediaAsset.objects.filter(pk=cover).update(content=original, is_active=False, version=2)
    assert write(client, token, 'post', path, request_data(state)).status_code == 409


@pytest.mark.parametrize('role', ['Collector','Verifier','Publisher'])
def test_non_editorial_bundle_request_denied(approved, role):
    _, _, issue_id, state, _, _ = approved
    client, token, _ = staff(role)
    assert write(client, token, 'post', BASE+f'issues/{issue_id}/compile/', request_data(state)).status_code == 403


def test_bundle_requires_csrf_and_exact_binding(approved):
    editor, _, issue_id, state, _, _ = approved
    client, token = login(editor)
    path = BASE+f'issues/{issue_id}/compile/'
    body = request_data(state)
    assert Client().post(path, body, content_type='application/json').status_code == 403
    assert client.post(path, body, content_type='application/json').status_code == 403
    assert write(client, token, 'post', path, request_data(state, expected_version=999)).status_code == 409
    assert write(client, token, 'post', path, request_data(state, format='pdf')).status_code == 400
    assert write(client, token, 'post', path, request_data(state, path='/tmp/file')).status_code == 400
    assert write(client, token, 'post', BASE+'issues/00000000-0000-0000-0000-000000000000/compile/', body).status_code == 404


def test_html_preview_bound_and_corrupt_media(approved, monkeypatch):
    editor, _, issue_id, state, _, cover = approved
    client, token = login(editor)
    path = BASE+f'issues/{issue_id}/compile/'
    body = request_data(state, format='html')
    with monkeypatch.context() as m:
        m.setattr('editorial.bundle_api.MAX_HTML_MEDIA_BYTES', 1)
        m.setattr('editorial.bundle_api.build_bundle', lambda *args: pytest.fail('Unexpected media read'))
        assert write(client, token, 'post', path, body).status_code == 409
    original = bytes(MediaAsset.objects.get(pk=cover).content)
    MediaAsset.objects.filter(pk=cover).update(content=b'x'*len(original))
    assert write(client, token, 'post', path, body).status_code == 409
    MediaAsset.objects.filter(pk=cover).update(content=original, is_active=False, version=2)
    assert write(client, token, 'post', path, body).status_code == 409
