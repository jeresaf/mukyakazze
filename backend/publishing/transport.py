import hmac
import json
import time
from http.client import HTTPConnection
from uuid import uuid4

from django.db import transaction
from django.utils import timezone

from .models import Outbox, Stream
from .service import reconcile
from .source import Conflict, lock_sources
from .wire import GENESIS, MAX_SEQUENCE, STREAM, canonical, environment, sign


def sequence_digest(sequence):
    return GENESIS if sequence == 0 else Outbox.objects.filter(sequence=sequence).values_list('digest', flat=True).first()


@transaction.atomic
def export(cursor):
    lock_sources()
    stream = Stream.objects.select_for_update().get(pk=1)
    reconcile(stream)
    sequence = cursor['sequence']
    if (cursor['target'] > stream.sequence or sequence > stream.sequence or
            cursor['digest'] != sequence_digest(sequence) or
            stream.acknowledged_digest != sequence_digest(stream.acknowledged)):
        raise Conflict('Source does not cover trusted operational history.')
    entries = list(Outbox.objects.filter(sequence__gt=sequence).order_by('sequence').values_list('entry', flat=True)[:50])
    watermark = {'version': 1, 'stream': STREAM, 'environment': environment(), 'sequence': stream.sequence,
                 'digest': stream.digest, 'issuedAt': time.time_ns() // 1_000_000, 'suspended': False}
    return watermark, entries


def send(key, command):
    nonce = str(uuid4())
    body = canonical({**command, 'environment': environment(), 'nonce': nonce})
    conn = HTTPConnection('127.0.0.1', 3193, timeout=5)
    try:
        conn.request('POST', '/sync', body=body, headers={'X-Publication-Mac': sign(key, '09B request', body)})
        response = conn.getresponse()
        if response.status != 200:
            raise Conflict('Operational ingestion did not acknowledge the command.')
        raw = response.read(4097)
        if len(raw) > 4096:
            raise Conflict('Operational acknowledgement exceeded limits.')
    finally:
        conn.close()
    wrapper = json.loads(raw)
    signed = wrapper['body'].encode()
    if not hmac.compare_digest(sign(key, '09B acknowledgement', signed), wrapper['signature']):
        raise Conflict('Invalid operational acknowledgement signature.')
    ack = json.loads(signed)
    if (set(ack) != {'nonce', 'environment', 'sequence', 'digest', 'quarantine', 'target'}
            or ack['nonce'] != nonce or ack['environment'] != environment()
            or any(type(ack[field]) is not int or not 0 <= ack[field] <= MAX_SEQUENCE for field in ('sequence', 'target'))
            or type(ack['quarantine']) is not bool or ack['digest'] != sequence_digest(ack['sequence'])):
        raise Conflict('Invalid operational acknowledgement.')
    return ack


def synchronize(key):
    cursor = send(key, {'kind': 'status'})
    watermark, entries = export(cursor)
    body = canonical({'watermark': watermark, 'entries': entries})
    expected = entries[-1]['sequence'] if entries else cursor['sequence']
    caught_up = expected == watermark['sequence']
    ack = send(key, {'kind': 'batch', 'reconcile': caught_up,
                     'message': {'body': body.decode(), 'mac': sign(key, '09B batch', body)}})
    if ack['sequence'] != expected or ack['target'] != watermark['sequence'] or (caught_up and ack['quarantine']):
        raise Conflict('Operational reader did not reconcile.')
    with transaction.atomic():
        stream = Stream.objects.select_for_update().get(pk=1)
        if ack['sequence'] >= stream.acknowledged:
            stream.acknowledged = ack['sequence']
            stream.acknowledged_digest = ack['digest']
            stream.acknowledged_at = timezone.now()
            stream.save(update_fields=['acknowledged', 'acknowledged_digest', 'acknowledged_at'])
    return caught_up
