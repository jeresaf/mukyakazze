"""Authenticated internal compilation/export; never grants publication authority."""
from django.db import transaction
from django.http import FileResponse, HttpResponse
from hashlib import sha256
from rest_framework import permissions, serializers
from rest_framework.exceptions import NotFound
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.serializers import StrictSerializer
from catalog.models import MediaAsset
from .bundle_contract import build_bundle
from .compilation import asset_descriptor, compile_snapshot
from .models import Issue
from .layout import read_bundle, render_html
from .snapshot_contract import SnapshotConflict


MAX_HTML_MEDIA_BYTES = 16 * 1024 * 1024


class CompilationAccess(permissions.BasePermission):
    def has_permission(self, request, view):
        return (request.user.is_authenticated and request.user.is_active
                and request.user.has_perms(('editorial.view_issue', 'editorial.change_issue',
                                            'catalog.view_mediaasset')))


class CompilationInput(StrictSerializer):
    expected_version = serializers.IntegerField(min_value=1)
    fingerprint = serializers.RegexField(r'^[0-9a-f]{64}$')
    decision_id = serializers.UUIDField()
    format = serializers.ChoiceField(choices=['snapshot', 'bundle', 'html'], default='snapshot')


def load_asset(descriptor):
    # compile_snapshot has already locked the referenced media rows through readiness.
    # Inspect stored length before selecting bytes to avoid loading corrupt oversized data.
    from django.db.models import Func, IntegerField
    row = MediaAsset.objects.defer('content').annotate(actual_size=Func('content', function='octet_length', output_field=IntegerField())).filter(pk=descriptor['id']).first()
    if row is None or asset_descriptor(row) != descriptor or row.actual_size != descriptor['size_bytes']:
        raise SnapshotConflict('Approved media descriptor or size changed.')
    return bytes(row.content)


class MagazineCompilation(APIView):
    permission_classes = [CompilationAccess]
    parser_classes = [JSONParser]

    @transaction.atomic
    def post(self, request, pk):
        data = CompilationInput(data=request.data)
        data.is_valid(raise_exception=True)
        values = dict(data.validated_data)
        output_format = values.pop('format')
        try:
            compiled = compile_snapshot(actor=request.user, issue_id=pk, **values)
            if output_format == 'snapshot':
                return Response(compiled, headers={'Cache-Control': 'private, no-store'})
            # HTML is an internal attachment, not an executable same-origin page.
            # Keep synchronous preview substantially below the full bundle limit.
            if output_format == 'html' and sum(x['size_bytes'] for x in compiled['snapshot']['media']) > MAX_HTML_MEDIA_BYTES:
                raise SnapshotConflict('HTML preview exceeds 16 MiB media limit; use the offline bundle exporter.')
            file, digest = build_bundle(compiled, load_asset)
            if output_format == 'html':
                with file:
                    verified, assets = read_bundle(file, digest)
                    html = render_html(verified, assets)
                issue = verified['snapshot']['issue']
                response = HttpResponse(html, content_type='text/html; charset=utf-8')
                response['Content-Disposition'] = f'attachment; filename="mukyakazze-{issue["number"]}-v{issue["version"]}-internal.html"'
                response['Cache-Control'] = 'private, no-store'
                response['X-Snapshot-SHA256'] = verified['sha256']
                response['X-HTML-SHA256'] = sha256(html).hexdigest()
                response['Content-Security-Policy'] = "default-src 'none'; img-src data:; style-src 'unsafe-inline'; sandbox; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
                response['X-Content-Type-Options'] = 'nosniff'
                return response
        except Issue.DoesNotExist:
            raise NotFound('Issue not found.')
        except SnapshotConflict as exc:
            return Response({'code': 'compilation_conflict', 'message': str(exc)}, status=409,
                            headers={'Cache-Control': 'private, no-store'})
        issue = compiled['snapshot']['issue']
        try:
            response = FileResponse(file, as_attachment=True, content_type='application/zip',
                                    filename=f"mukyakazze-{issue['number']}-v{issue['version']}-internal.zip")
            response['Cache-Control'] = 'private, no-store'
            response['X-Snapshot-SHA256'] = compiled['sha256']
            response['X-Bundle-SHA256'] = digest
            response['X-Content-Type-Options'] = 'nosniff'
            return response
        except BaseException:
            file.close()
            raise
