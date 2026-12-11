"""Versioned editorial draft exchange. The legacy Events intake stays separate."""
from datetime import datetime, time
from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile

from django.core import signing
from django.db import transaction
from django.http import HttpResponse
from openpyxl import Workbook, load_workbook
from rest_framework import serializers
from rest_framework.generics import get_object_or_404
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import AuditEvent
from accounts.services import audit
from accounts.strong_auth import require_step_up
from catalog.directory import directory_lock
from catalog.models import Category, MediaAsset, Sponsor
from events.models import Occurrence
from events.workbook_archive import validate_archive
from events.workbooks import MAX_FILE, safe_row

from .api import EditorialAccess, IssueCreate, IssueEdit, Entry, eligible, week_end
from .features import FEATURE_FIELDS, FeatureInput, Teaser, Tip, feature_snapshot, teaser_snapshot
from .models import ComingUp, Issue, IssueEvent
from .presentation import CoverInput, CoverLine, GridEntry, cover_snapshot, slot_for

SCHEMA = 'mukyakazze.editorial/1'
ACTION = 'issue_workbook_imported'
SHEETS = {
    'Workbook': (('schema',), 1),
    'Issue': (('id', 'expected_version', 'number', 'week_start', 'grid_day', 'grid_explicit', 'picks_title', 'picks_byline', 'picks_intro'), 1),
    'Cover': (('accent', 'name', 'subtitle', 'photo_id', 'headshot_id'), 1),
    'Cover Lines': (('title', 'body'), 3),
    'Feature': (('feature_title', 'feature_subtitle', 'feature_kicker', 'sponsor_id', 'sponsor_logo_id',
                 'website_label', 'whatsapp_label', 'submission_contact'), 1),
    'Feature Tips': (('title', 'body'), 5),
    'Coming Up': (('date', 'name', 'place', 'category_id', 'source'), 30),
    'Roster': (('occurrence_id', 'occurrence_version', 'rank', 'why_go', 'curator_playing', 'paid_feature'), 500),
    'Grid': (('occurrence_id', 'occurrence_version', 'span'), 500),
}


def read(upload):
    if not upload or not upload.name.lower().endswith('.xlsx') or upload.size > MAX_FILE:
        raise serializers.ValidationError('Select an XLSX file no larger than 5 MiB.')
    data = upload.read(MAX_FILE + 1)
    if len(data) > MAX_FILE:
        raise serializers.ValidationError('Workbook exceeds its size limit.')
    try:
        with ZipFile(BytesIO(data)) as archive:
            validate_archive(archive, reject_external_relationships=True)
        book = load_workbook(BytesIO(data), read_only=True, data_only=False, keep_links=False)
    except Exception as error:
        raise serializers.ValidationError('Invalid or unsupported XLSX workbook.') from error
    try:
        if set(book.sheetnames) != set(SHEETS):
            raise serializers.ValidationError('Use the versioned editorial template with all required sheets.')
        result = {}
        for name, (columns, maximum) in SHEETS.items():
            sheet = book[name]
            sheet.reset_dimensions()
            # Read beyond the expected width to reject unknown columns, with a fixed parser bound.
            rows = sheet.iter_rows()
            header = next(rows, ())
            if tuple(cell.value for cell in header) != columns:
                raise serializers.ValidationError(f'{name}: template headers do not match.')
            result[name] = []
            for index, row in enumerate(rows, 2):
                if index > maximum + 1 or len(row) > len(columns):
                    raise serializers.ValidationError(f'{name}: worksheet bounds exceeded.')
                if any(cell.data_type in ('f', 'e') for cell in row):
                    raise serializers.ValidationError(f'{name}, row {index}: formulas and Excel errors are prohibited.')
                values = [cell.value for cell in row]
                values = [value.date() if isinstance(value, datetime) and value.time() == time.min
                          and column in ('week_start', 'grid_day', 'date') else value
                          for column, value in zip(columns, values)]
                if any(value is not None for value in values):
                    values += [None] * (len(columns) - len(values))
                    result[name].append((index, dict(zip(columns, values))))
        if result['Workbook'] != [(2, {'schema': SCHEMA})]:
            raise serializers.ValidationError('Unsupported editorial workbook version.')
        return sha256(data).hexdigest(), result
    except serializers.ValidationError:
        raise
    except Exception as error:
        raise serializers.ValidationError('Unable to read editorial worksheets.') from error
    finally:
        book.close()


def plan(sheets, *, committing=False):
    checks = []

    def check(sheet, row, message, level='error'):
        checks.append({'sheet': sheet, 'row': row, 'message': str(message), 'level': level})

    def clean(sheet, validator, row, values):
        form = validator(data=values)
        if form.is_valid():
            return dict(form.validated_data)
        for field, errors in form.errors.items():
            check(sheet, row, f'{field}: {errors}')
        return {}

    def one(sheet):
        if not sheets[sheet]:
            check(sheet, 2, 'Required worksheet row is empty.')
            return {}
        return sheets[sheet][0][1].copy()

    def lines(sheet, validator, **defaults):
        return [(row, clean(sheet, validator, row, {k: defaults.get(k) if v is None and k in defaults else v
                                                   for k, v in values.items()})) for row, values in sheets[sheet]]

    source = one('Issue')
    identity = source.get('id')
    version = source.get('expected_version')
    grid_explicit = source.get('grid_explicit')
    if type(grid_explicit) is not bool:
        check('Issue', 2, 'Use TRUE or FALSE for explicit grid mode.')
    if not grid_explicit and sheets['Grid']:
        check('Grid', 2, 'Explicit grid mode is required for grid placements.')
    issue_fields = {key: source.get(key) for key in ('number', 'week_start')}
    if source.get('grid_day') is not None:
        issue_fields['grid_day'] = source['grid_day']
    issue_ref = clean('Issue', IssueCreate, 2, issue_fields)
    text = clean('Issue', IssueEdit, 2, {'expected_version': version if version is not None else 1,
                **{key: source.get(key) or '' for key in ('picks_title', 'picks_byline', 'picks_intro')}})
    issue = None
    if identity is not None:
        try:
            issue = Issue.objects.filter(pk=serializers.UUIDField().run_validation(identity)).first()
        except serializers.ValidationError:
            pass
        if (not issue or not issue_ref or type(version) is not int or version != issue.version or issue.number != issue_ref['number']
                or issue.week_start != issue_ref['week_start']):
            check('Issue', 2, 'The issue identity, number, week or expected version no longer matches.')
    elif version is not None or (issue_ref and (Issue.objects.filter(number=issue_ref['number']).exists()
                                               or Issue.objects.filter(week_start=issue_ref['week_start']).exists())):
        check('Issue', 2, 'This issue number or week is already in use, or the new issue has a version.')
    draft = Issue(**issue_ref) if issue_ref else None

    cover = one('Cover')
    for key in ('name', 'subtitle'):
        cover[key] = cover.get(key) or ''
    cover = clean('Cover', CoverInput, 2, {**cover, 'expected_version': 1,
                  'lines': [v for _, v in lines('Cover Lines', CoverLine, title='', body='')]})
    feature = {key: None for key in SHEETS['Feature'][0]}
    if sheets['Feature']:
        feature.update(sheets['Feature'][0][1])
    for key in FEATURE_FIELDS:
        feature.setdefault(key, '')
        if feature[key] is None:
            feature[key] = ''
    tips = lines('Feature Tips', Tip)
    for row, tip in tips:
        if len(tip.get('body', '')) > 110:
            check('Feature Tips', row, 'Tip exceeds the suggested 110-character layout length.', 'warning')
    feature = clean('Feature', FeatureInput, 2, {**feature, 'expected_version': 1, 'feature_tips': [v for _, v in tips]})
    assets = ((cover.get('photo_id'), 'cover', 'Cover'), (cover.get('headshot_id'), 'photo', 'Cover'),
              (feature.get('sponsor_logo_id'), 'logo', 'Feature'))
    asset_rows = MediaAsset.objects.defer('content').order_by('pk')
    if committing:
        asset_rows = asset_rows.select_for_update()
    asset_rows = asset_rows.in_bulk([pk for pk, _, _ in assets if pk])
    for pk, kind, sheet in assets:
        asset = asset_rows.get(pk)
        if pk and (not asset or not asset.is_active or asset.kind != kind):
            check(sheet, 2, f'Select an active {kind} asset by ID.')
    if feature.get('sponsor_id') and not Sponsor.objects.filter(pk=feature['sponsor_id'], is_active=True).exists():
        check('Feature', 2, 'Select an active sponsor by ID.')

    roster, roster_ids, ranks = [], {}, set()
    roster_rows = lines('Roster', Entry, why_go='', curator_playing=False, paid_feature=False)
    occurrences = Occurrence.objects.select_related('event__category').in_bulk(
        [v['occurrence_id'] for _, v in roster_rows if v])
    for source_row, entry in roster_rows:
        if not entry:
            continue
        pk, rank = entry['occurrence_id'], entry['rank']
        occurrence = occurrences.get(pk)
        if not draft or not occurrence or not eligible(draft, occurrence) or occurrence.version != entry['occurrence_version']:
            check('Roster', source_row, 'Select a current, verified occurrence within the issue week.')
        if pk in roster_ids or (rank is not None and rank in ranks):
            check('Roster', source_row, 'Duplicate occurrence or pick rank.')
        roster_ids[pk] = entry
        ranks.add(rank)
        roster.append(entry)

    grid, seen, occupied = [], set(), set()
    for row, entry in lines('Grid', GridEntry):
        if not entry:
            continue
        pk = entry['occurrence_id']
        occurrence = occurrences.get(pk)
        slot = slot_for(occurrence, draft.grid_day) if occurrence and draft else None
        if (pk in seen or not occurrence or slot is None or not draft or occurrence.editorial_date != draft.grid_day
                or not occurrence.event.category_id or occurrence.version != entry['occurrence_version']):
            check('Grid', row, 'Select a unique current roster occurrence on the grid day with a valid slot.')
            continue
        cells = {(occurrence.event.category_id, position) for position in range(slot, slot + entry['span'])}
        if slot + entry['span'] > 5 or occupied & cells:
            check('Grid', row, 'Placement exceeds the grid or overlaps an existing placement.')
        occupied.update(cells)
        seen.add(pk)
        grid.append({**entry, 'occurrence_id': str(pk)})
    if len({category for category, _ in occupied}) > 8:
        check('Grid', 2, 'More than eight category rows; refine the grid selection.', 'warning')

    teasers, seen = [], set()
    teaser_rows = lines('Coming Up', Teaser)
    categories = Category.objects.order_by('pk')
    if committing:
        categories = categories.select_for_update()
    categories = categories.in_bulk([entry['category_id'] for _, entry in teaser_rows if entry])
    for row, entry in teaser_rows:
        if not entry:
            continue
        key = (entry['date'], entry['name'].casefold(), entry['place'].casefold())
        if key in seen or not draft or entry['date'] <= week_end(draft):
            check('Coming Up', row, 'Choose a unique teaser after the issue week.')
        category = categories.get(entry['category_id'])
        if not category or not category.is_active:
            check('Coming Up', row, 'Select an active category by ID.')
        seen.add(key)
        teasers.append(entry)
    attrs = {key: value for key, value in text.items() if key != 'expected_version'}
    attrs.update(issue_ref)
    attrs.update({f'cover_{key}': cover[key] for key in ('accent', 'name', 'subtitle', 'lines') if key in cover})
    if cover:
        attrs.update(cover_photo_id=cover['photo_id'], headshot_id=cover['headshot_id'])
    attrs.update({key: value for key, value in feature.items() if key != 'expected_version'})
    if draft:
        attrs['grid_configuration'] = {'day': draft.grid_day.isoformat(), 'entries': grid} if grid_explicit else {}
    selections = [{'title': occurrences[item['occurrence_id']].event.title, 'rank': item['rank']}
                  for item in roster if item['occurrence_id'] in occurrences]
    return checks, issue, attrs, roster, teasers, selections


def export(issue):
    book = Workbook()
    book.remove(book.active)
    content = {'Workbook': [{'schema': SCHEMA}], 'Cover': [{'accent': '#FFD400'}], 'Issue': [{'grid_explicit': False, 'picks_title': "BUGY'S PICKS"}],
               'Feature': [{}]}
    if issue:
        cover = cover_snapshot(issue)
        content.update({
            'Issue': [{**{key: getattr(issue, key) for key in SHEETS['Issue'][0] if hasattr(issue, key)},
                       'id': str(issue.pk), 'expected_version': issue.version, 'grid_explicit': bool(issue.grid_configuration),
                       'week_start': issue.week_start.isoformat(), 'grid_day': issue.grid_day.isoformat()}],
            'Cover': [cover], 'Cover Lines': cover['lines'], 'Feature': [feature_snapshot(issue)],
            'Feature Tips': issue.feature_tips, 'Coming Up': teaser_snapshot(issue),
            'Roster': [{**row, 'occurrence_id': str(row['occurrence_id'])}
                       for row in issue.entries.values(*SHEETS['Roster'][0])],
            'Grid': issue.grid_configuration.get('entries', []),
        })
    for name, (columns, _) in SHEETS.items():
        sheet = book.create_sheet(name)
        safe_row(sheet, columns)
        for row in content.get(name, []):
            safe_row(sheet, [row.get(key) for key in columns])
    target = BytesIO()
    book.save(target)
    book.close()
    return HttpResponse(target.getvalue(), content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                        headers={'Content-Disposition': 'attachment; filename="editorial-v1.xlsx"', 'Cache-Control': 'private, no-store'})


class EditorialWorkbook(APIView):
    permission_classes = [EditorialAccess]
    parser_classes = [MultiPartParser]

    def get(self, request):
        identity = request.query_params.get('issue')
        issue = get_object_or_404(Issue, pk=serializers.UUIDField().run_validation(identity)) if identity else None
        return export(issue)

    @transaction.atomic
    def post(self, request):
        mode = request.data.get('mode')
        if mode not in ('preview', 'commit'):
            raise serializers.ValidationError('Select preview or commit.')
        checksum, sheets = read(request.FILES.get('file'))
        identity = [str(request.user.pk), request.user.session_version, checksum]
        if mode == 'commit':
            require_step_up(request)
            try:
                token = signing.loads(request.data.get('token', ''), salt=SCHEMA, max_age=1800)
            except signing.BadSignature:
                raise serializers.ValidationError('Preview the exact workbook again before committing.') from None
            if token != identity or request.data.get('confirm') != 'yes':
                raise serializers.ValidationError('Confirm the preview of the exact workbook.')
            directory_lock()
            previous = AuditEvent.objects.filter(action=ACTION, details__sha256=checksum).first()
            if previous:
                if previous.actor_id != request.user.pk:
                    return Response({'message': 'This workbook has already been committed.'}, status=409)
                return Response({'issue': previous.target_id, 'version': previous.details['version'], 'replayed': True})
        checks, issue, attrs, roster, teasers, selections = plan(sheets, committing=mode == 'commit')
        ready = not any(item['level'] == 'error' for item in checks)
        result = {'checks': checks, 'can_commit': ready, 'roster': len(roster), 'teasers': len(teasers),
                  'issue_number': attrs.get('number'), 'week_start': attrs.get('week_start'),
                  'previous_version': issue.version if issue else None, 'selections': selections,
                  'cover_name': attrs.get('cover_name'), 'feature_title': attrs.get('feature_title')}
        if mode == 'preview':
            return Response({**result, 'token': signing.dumps(identity, salt=SCHEMA) if ready else None})
        if not ready:
            return Response(result, status=409)
        if issue:
            for key, value in attrs.items():
                setattr(issue, key, value)
            issue.version += 1
            issue.save()
            issue.entries.all().delete()
            issue.teasers.all().delete()
        else:
            issue = Issue.objects.create(created_by=request.user, **attrs)
        IssueEvent.objects.bulk_create([IssueEvent(issue=issue, **entry) for entry in roster])
        ComingUp.objects.bulk_create([ComingUp(issue=issue, position=index, **entry) for index, entry in enumerate(teasers, 1)])
        audit(request.user, ACTION, issue.pk, sha256=checksum, schema=SCHEMA, version=issue.version,
              roster=len(roster), teasers=len(teasers))
        return Response({'issue': issue.pk, 'version': issue.version, 'replayed': False}, status=201)
