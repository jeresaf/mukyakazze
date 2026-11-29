"""Negative write, file and proxy regression contracts for Phase 05B.3B."""
from io import BytesIO
from uuid import UUID
from zipfile import ZipFile, ZIP_DEFLATED
import warnings

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from PIL.PngImagePlugin import PngInfo

from accounts.models import AuditEvent
from accounts.network import login_client_address
from catalog.models import MediaAsset
from config.security import parse_trusted_login_proxies
from events.models import Occurrence
from test_events import staff, catalog
from test_sponsors_media import upload
from test_workbooks import submit, workbook

pytestmark = pytest.mark.django_db
BASE = '/api/v1/admin/'
UNKNOWN = str(UUID(int=0))


@pytest.mark.parametrize('peer,header,expected', [
    ('192.0.2.1', '198.51.100.1', '192.0.2.1'),
    ('10.23.0.2', '198.51.100.1', '198.51.100.1'),
    ('10.23.0.2', '198.51.100.1, 198.51.100.2', '10.23.0.2'),
    ('10.23.0.2', 'invalid', '10.23.0.2'),
    ('10.23.0.2', None, '10.23.0.2'),
    ('::ffff:10.23.0.2', '::ffff:198.51.100.1', '198.51.100.1'),
    ('2001:db8::1', '198.51.100.1', '2001:db8::1'),
    ('invalid', '198.51.100.1', 'unknown'),
])
def test_proxy_identity(peer, header, expected):
    with override_settings(TRUSTED_LOGIN_PROXY_NETWORKS=parse_trusted_login_proxies('10.23.0.2/32')):
        assert login_client_address({'REMOTE_ADDR': peer, 'HTTP_X_REAL_IP': header,
                                     'HTTP_X_FORWARDED_FOR': '203.0.113.1'}) == expected


@pytest.mark.parametrize('value', ['0.0.0.0/0', '::/0', '10.23.0.2/24', 'not-a-network'])
def test_proxy_configuration_rejects_unsafe_values(value):
    with pytest.raises(ImproperlyConfigured):
        parse_trusted_login_proxies(value)


def test_default_does_not_trust_headers():
    with override_settings(TRUSTED_LOGIN_PROXY_NETWORKS=()):
        assert login_client_address({'REMOTE_ADDR': '10.23.0.2', 'HTTP_X_REAL_IP': '198.51.100.1'}) == '10.23.0.2'


@pytest.mark.parametrize('role', ['Collector', 'Verifier', 'Publisher'])
def test_read_only_module_writes_denied(role):
    c, token, _ = staff(role, role.lower())
    before = AuditEvent.objects.count()
    for resource in ('users', 'categories', 'countries', 'cities', 'areas', 'venues', 'promoters', 'sponsors', 'media', 'issues'):
        # The media endpoint accepts multipart uploads, not JSON. Test authorization with a valid request format.
        response = upload(c, token) if resource == 'media' else c.post(
            BASE+resource+'/', {}, content_type='application/json', HTTP_X_CSRFTOKEN=token)
        assert response.status_code == 403, (role, resource, response.status_code)
        response = c.patch(BASE+resource+'/'+UNKNOWN+'/', {}, content_type='application/json', HTTP_X_CSRFTOKEN=token)
        assert response.status_code == 403, (role, resource, response.status_code)
    assert c.post(BASE+'events/workbook/import/', {}, HTTP_X_CSRFTOKEN=token).status_code == 403
    assert c.put(BASE+'events/'+UNKNOWN+'/assignments/', {}, content_type='application/json', HTTP_X_CSRFTOKEN=token).status_code == 403
    assert AuditEvent.objects.count() == before


@pytest.mark.parametrize('member', ['../bad.xml', '/bad.xml', 'xl/../bad.xml', 'xl\\bad.xml',
                                    'XL/ExternalLinks/externalLink1.xml', 'xl/activeX/control.xml',
                                    'xl/embeddings/object.bin', 'XL/WORKBOOK.XML', 'xl/workbook.xml'])
def test_workbook_rejects_ambiguous_archive(catalog, member):
    c, token, _ = staff('Editor', 'archive')
    buf = BytesIO(workbook())
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', UserWarning)
        with ZipFile(buf, 'a', ZIP_DEFLATED) as archive:
            archive.writestr(member, b'<synthetic/>')
    response = submit(c, token, buf.getvalue())
    assert response.status_code == 400, response.content
    assert Occurrence.objects.count() == 0
    assert not AuditEvent.objects.filter(action='event_workbook_imported').exists()


def test_workbook_rejects_active_content_declaration(catalog):
    c, token, _ = staff('Editor', 'manifest')
    output = BytesIO()
    with ZipFile(BytesIO(workbook())) as source, ZipFile(output, 'w', ZIP_DEFLATED) as target:
        for member in source.infolist():
            content = source.read(member)
            if member.filename == '[Content_Types].xml':
                content = content.replace(b'</Types>', b'<Override PartName="/xl/renamed.bin" ContentType="application/vnd.ms-office.vbaProject"/></Types>')
                assert b'renamed.bin' in content
            target.writestr(member.filename, content)
        target.writestr('xl/renamed.bin', b'synthetic')
    assert submit(c, token, output.getvalue()).status_code == 400
    assert Occurrence.objects.count() == 0


@pytest.mark.parametrize('kind', ['truncated', 'oversized_dimensions', 'animated', 'svg'])
def test_media_rejects_malformed_content(kind):
    c, token, _ = staff('Editor', 'media')
    buf = BytesIO()
    if kind == 'oversized_dimensions':
        Image.new('L', (4001, 3000)).save(buf, 'PNG')
    elif kind == 'animated':
        Image.new('RGB', (8, 8), 'red').save(buf, 'PNG', save_all=True,
            append_images=[Image.new('RGB', (8, 8), 'blue')], duration=100)
    elif kind == 'truncated':
        Image.new('RGB', (16, 12)).save(buf, 'PNG')
        buf = BytesIO(buf.getvalue()[:35])
    else:
        buf.write(b'<svg xmlns="http://www.w3.org/2000/svg"/>')
    response = upload(c, token, SimpleUploadedFile('fake.png', buf.getvalue(), content_type='image/png'))
    assert response.status_code == 400, response.content
    assert MediaAsset.objects.count() == 0
    assert not AuditEvent.objects.filter(action='media_created').exists()


def test_media_reencoding_strips_metadata():
    c, token, _ = staff('Editor', 'metadata')
    buf = BytesIO()
    metadata = PngInfo(); metadata.add_text('Comment', 'synthetic private metadata')
    Image.new('RGB', (16, 12), 'green').save(buf, 'PNG', pnginfo=metadata)
    response = upload(c, token, SimpleUploadedFile('image.png', buf.getvalue(), content_type='image/png'))
    assert response.status_code == 201, response.content
    row = MediaAsset.objects.get()
    with Image.open(BytesIO(bytes(row.content))) as cleaned:
        assert 'Comment' not in cleaned.info
        assert cleaned.size == (16, 12)
    assert b'synthetic private metadata' not in bytes(row.content)
