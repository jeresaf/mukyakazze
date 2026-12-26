import hashlib
import io
import os
import re
import stat
from copy import deepcopy
from zoneinfo import ZoneInfo

from django.db import connection
from PIL import Image, ImageOps, UnidentifiedImageError

from events.models import Occurrence
from .filesystem import sync_directory
from .wire import IMAGE_LIMIT, digest, image_root

# All writers, including imports and bulk updates, enter the same database
# fence. The publication side takes these locks before locking its stream row.
SOURCE_TABLES = (
    'accounts_auditevent', 'accounts_user', 'accounts_user_groups',
    'accounts_user_user_permissions', 'auth_group', 'auth_group_permissions', 'auth_permission',
    'catalog_area', 'catalog_category', 'catalog_city', 'catalog_country',
    'catalog_mediaasset', 'catalog_promoter', 'catalog_venue',
    'events_event', 'events_eventattachment', 'events_occurrence', 'events_price', 'events_verification',
)


class Conflict(ValueError):
    pass


def lock_sources():
    with connection.cursor() as cursor:
        cursor.execute('LOCK TABLE ' + ', '.join(SOURCE_TABLES) + ' IN SHARE MODE NOWAIT')


def reviewed(value, maximum):
    if not value.strip() or len(value) > maximum:
        raise Conflict('Public copy is missing or exceeds its contract limit.')
    return value


def public_price(tiers):
    if not tiers or all(row['kind'] in ('UNKNOWN', 'CONDITIONAL_FREE') for row in tiers):
        return {'kind': 'unknown', 'amount': None}
    if any(row['kind'] in ('UNKNOWN', 'CONDITIONAL_FREE') for row in tiers):
        raise Conflict('Review ambiguous ticket price tiers before publication.')
    amounts = [row['amount_ugx'] for row in tiers]
    if all(value == 0 for value in amounts):
        return {'kind': 'free', 'amount': 0}
    if any(not value or value > 100_000_000 for value in amounts):
        raise Conflict('Review mixed free and paid or out-of-range prices.')
    return {'kind': 'from' if len(tiers) > 1 else 'priced', 'amount': min(amounts)}


def record(pk):
    row = Occurrence.objects.select_related(
        'event__category', 'event__promoter', 'venue__area__city__country', 'poster',
    ).filter(pk=pk, status='VERIFIED', is_cancelled=False).defer('poster__content').first()
    if not row or not row.venue_id or not row.starts_at or not row.event.category_id:
        raise Conflict('A current verified occurrence and active catalog are required.')
    decision = row.decisions.filter(action='verify', version=row.version).first()
    event, venue = row.event, row.venue
    refs = [event.category, venue, venue.area, venue.area.city, venue.area.city.country]
    if event.promoter_id:
        refs.append(event.promoter)
    if row.poster_id:
        refs.append(row.poster)
    if not decision or any(not item.is_active for item in refs):
        raise Conflict('The verification or a catalog dependency is no longer current.')
    tiers = list(row.prices.order_by('tier', 'pk').values('pk', 'tier', 'kind', 'amount_ugx', 'note', 'ticket_url'))
    attachments = list(row.attachments.select_related('asset').defer('asset__content').order_by('position'))
    dependencies = [('event', str(event.pk)), ('occurrence', str(row.pk)), ('verification', str(decision.pk))]
    dependencies += [(item._meta.model_name, str(item.pk)) for item in refs]
    dependencies += [('mediaasset', str(item.asset_id)) for item in attachments]
    dependencies += [('price', str(tier.pop('pk'))) for tier in tiers]
    category = event.category
    category_key = 'category-' + hashlib.sha256(str(category.pk).encode()).hexdigest()[:24]
    timestamp = lambda value: value.astimezone(ZoneInfo('Africa/Kampala')).isoformat(timespec='milliseconds') if value else None
    snapshot = {
        'category': {'id': category_key, 'slug': category_key, 'label': reviewed(category.label, 160),
                     'description': reviewed(category.label, 240)},
        'event': {'title': reviewed(event.title, 160), 'description': reviewed(event.description, 2800),
                  'startsAt': timestamp(row.starts_at), 'endsAt': timestamp(row.ends_at),
                  'category': {'slug': category_key, 'label': category.label},
                  'venue': {'name': reviewed(venue.name, 160), 'locality': reviewed(venue.area.name, 160)},
                  'organizer': {'name': reviewed(event.promoter.name, 160)} if event.promoter_id else None,
                  'address': None, 'price': public_price(tiers), 'asset': None},
    }
    binding = {
        'version': row.version, 'decision': str(decision.pk), 'event': str(event.pk), 'tiers': tiers,
        'refs': [(str(item.pk), item.version, item.is_active, getattr(item, 'sha256', None)) for item in refs],
        'attachments': [(str(item.asset_id), item.position, item.asset.version, item.asset.is_active, item.asset.sha256)
                        for item in attachments],
        'posterAlt': row.poster.alt_text if row.poster_id else None, 'snapshot': deepcopy(snapshot),
    }
    return row, decision, snapshot, digest(binding), sorted(set(dependencies)), binding


def verify_image(asset):
    data = bytes(asset.content)
    if len(data) != asset.size_bytes or len(data) > 5 * 1024 * 1024 or hashlib.sha256(data).hexdigest() != asset.sha256:
        raise Conflict('Source image integrity check failed.')
    expected_format = {'image/png': 'PNG', 'image/jpeg': 'JPEG'}.get(asset.mime_type)
    if not expected_format:
        raise Conflict('Source image type or dimensions are invalid.')
    try:
        with Image.open(io.BytesIO(data), formats=(expected_format,)) as source:
            if (source.format != expected_format
                    or source.size != (asset.width, asset.height) or source.width * source.height > 12_000_000
                    or getattr(source, 'n_frames', 1) != 1):
                raise Conflict('Source image type or dimensions are invalid.')
            converted = ImageOps.exif_transpose(source).convert('RGB')
            clean = Image.new('RGB', converted.size)
            clean.paste(converted)
            clean.thumbnail((1200, 1200))
            buffer = io.BytesIO()
            clean.save(buffer, 'PNG')
    except (OSError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise Conflict('Source image could not be decoded safely.') from exc
    data = buffer.getvalue()
    if not 0 < len(data) <= IMAGE_LIMIT:
        raise Conflict('Public image exceeds the derivative byte limit.')
    checksum = hashlib.sha256(data).hexdigest()
    root = image_root()
    target = root / (checksum + '.png')
    if not target.exists():
        temporary = root / (os.urandom(16).hex() + '.tmp')
        try:
            with temporary.open('xb') as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            temporary.chmod(0o400)
            try:
                os.link(temporary, target)
            except FileExistsError:
                pass
        finally:
            temporary.unlink(missing_ok=True)
    staged_bytes({'version': 1, 'sha256': checksum, 'bytes': len(data)})
    sync_directory(root)
    return {'width': clean.width, 'height': clean.height, 'bytes': len(data), 'sha256': checksum,
            'type': 'image/png', 'alt': reviewed(re.sub(r'\s+', ' ', asset.alt_text).strip(), 180)}


def staged_bytes(image):
    checksum, size = image['sha256'], image['bytes']
    if image['version'] != 1 or not re.fullmatch(r'[a-f0-9]{64}', checksum) or not 0 < size <= IMAGE_LIMIT:
        raise Conflict('Invalid derivative descriptor.')
    fd = os.open(image_root() / (checksum + '.png'), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        file = os.fstat(stream.fileno())
        if not stat.S_ISREG(file.st_mode) or file.st_size != size:
            raise Conflict('Public image storage metadata changed.')
        data = stream.read(size + 1)
    if len(data) != size or hashlib.sha256(data).hexdigest() != checksum:
        raise Conflict('Public image integrity check failed.')
    return data
