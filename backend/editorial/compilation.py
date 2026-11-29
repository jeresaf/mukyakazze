"""Internal, read-only compilation of an independently approved editorial revision.

The returned document is not a published release or an asset bundle. No network
access, file reads, rendering, storage, audit mutation or publication occurs here.
"""
import re
from django.core.exceptions import PermissionDenied
from django.db import transaction
from catalog.directory import directory_lock
from catalog.models import MediaAsset
from .api import week_end
from .models import Issue
from .presentation import KAMPALA, grid_data
from .readiness import review_state
from .snapshot_contract import SCHEMA_VERSION, SnapshotConflict, envelope


def local_time(value):
    return value.astimezone(KAMPALA).isoformat() if value is not None else None


def asset_descriptor(asset):
    if (not asset.is_active or asset.mime_type not in ('image/png', 'image/jpeg')
            or not re.fullmatch(r'[0-9a-f]{64}', asset.sha256)
            or not 0 < asset.size_bytes <= 5 * 1024 * 1024):
        raise SnapshotConflict('Invalid approved media descriptor.')
    return {'id': str(asset.pk), 'version': asset.version, 'kind': asset.kind,
            'mime_type': asset.mime_type, 'width': asset.width, 'height': asset.height,
            'size_bytes': asset.size_bytes, 'sha256': asset.sha256,
            'alt_text': asset.alt_text}


@transaction.atomic
def compile_snapshot(*, actor, issue_id, expected_version, fingerprint, decision_id):
    """Compile only an exact current approval. Do not use for public delivery.

    The approval locks are acquired in the same order as IssueReview. Category,
    sponsor and media locks taken by readiness() remain held while materializing
    descriptors. Callers must provide the approval version, fingerprint and ID.
    """
    if not actor.is_authenticated or not actor.is_active or not actor.has_perms((
            'editorial.view_issue', 'editorial.change_issue', 'catalog.view_mediaasset')):
        raise PermissionDenied('Editorial compilation is restricted to authorized staff.')
    directory_lock()
    issue = Issue.objects.select_for_update().get(pk=issue_id)
    state = review_state(issue, actor)
    if (state['state'] != 'APPROVED' or not state['ready']
            or expected_version != state['version'] or fingerprint != state['fingerprint']
            or str(decision_id) != state['decision_id']):
        raise SnapshotConflict('An exact current independent editorial approval is required.')

    ids = {x for x in (issue.cover_photo_id, issue.headshot_id, issue.sponsor_logo_id) if x}
    events = []
    entries = issue.entries.select_related('occurrence__event__category',
        'occurrence__venue__area__city__country').order_by('occurrence__editorial_date',
        'occurrence__starts_at', 'occurrence_id')
    for item in entries:
        row = item.occurrence
        category = row.event.category
        venue = row.venue
        attachments = list(row.attachments.order_by('position', 'pk').values_list('asset_id', flat=True))
        ids.update(attachments)
        if row.poster_id:
            ids.add(row.poster_id)
        events.append({
            'occurrence_id': str(row.pk), 'occurrence_version': row.version,
            'title': row.event.title, 'description': row.event.description,
            'editorial_date': row.editorial_date.isoformat(),
            'starts_at': local_time(row.starts_at), 'ends_at': local_time(row.ends_at),
            'category': {'id': str(category.pk), 'name': category.label,
                         'colour': category.colour, 'order': category.display_order},
            'venue': {'name': venue.name, 'area': venue.area.name,
                      'city': venue.area.city.name, 'country': venue.area.city.country.name},
            'prices': list(row.prices.order_by('tier', 'pk').values('tier', 'kind', 'amount_ugx', 'note', 'ticket_url')),
            'poster_id': str(row.poster_id) if row.poster_id else None,
            'attachment_ids': [str(x) for x in attachments],
            'rank': item.rank, 'why_go': item.why_go, 'curator_playing': item.curator_playing,
            'paid_feature': item.paid_feature,
        })
    assets = MediaAsset.objects.defer('content').filter(pk__in=ids).order_by('pk')
    manifest = [asset_descriptor(asset) for asset in assets]
    if {x['id'] for x in manifest} != {str(x) for x in ids}:
        raise SnapshotConflict('Approved media references are incomplete.')
    grid = grid_data(issue)
    if grid['warnings']:
        raise SnapshotConflict('Approved grid is no longer valid.')
    document = {
        'schema': SCHEMA_VERSION,
        'purpose': 'INTERNAL_EDITORIAL_PREVIEW',
        'issue': {'id': str(issue.pk), 'number': issue.number, 'version': issue.version,
                  'week_start': issue.week_start.isoformat(), 'week_end': week_end(issue).isoformat(),
                  'timezone': 'Africa/Kampala'},
        'approval': {'decision_id': state['decision_id'], 'fingerprint': state['fingerprint']},
        'cover': {'accent': issue.cover_accent, 'name': issue.cover_name,
                  'subtitle': issue.cover_subtitle,
                  'lines': [{'title': x['title'], 'body': x['body']} for x in issue.cover_lines],
                  'photo_id': str(issue.cover_photo_id), 'headshot_id': str(issue.headshot_id)},
        'picks': {'title': issue.picks_title, 'byline': issue.picks_byline, 'intro': issue.picks_intro,
                  'occurrence_ids': [x['occurrence_id'] for x in sorted(
                      (x for x in events if x['rank'] is not None), key=lambda x: x['rank'])]},
        'events': events,
        'night_grid': {'day': grid['grid_day'], 'slots': list(grid['slots']),
                       'placements': [{k: x[k] for k in ('occurrence_id', 'category_id', 'slot', 'span')}
                                      for x in grid['placements']]},
        'feature': {'title': issue.feature_title, 'subtitle': issue.feature_subtitle,
                    'kicker': issue.feature_kicker,
                    'tips': [{'title': x['title'], 'body': x['body']} for x in issue.feature_tips],
                    'sponsor': {'name': issue.sponsor.name, 'logo_id': str(issue.sponsor_logo_id)}
                               if issue.sponsor_id else None},
        'contacts': {'website_label': issue.website_label, 'whatsapp_label': issue.whatsapp_label,
                     'submission_contact': issue.submission_contact},
        'coming_up': [{'date': x.date.isoformat(), 'name': x.name, 'place': x.place,
                       'category': x.category.label, 'position': x.position,
                       'verification_status': 'UNVERIFIED_EDITORIAL_TEASER'}
                      for x in issue.teasers.select_related('category').order_by('position', 'pk')],
        'media': manifest,
    }
    return envelope(document)
