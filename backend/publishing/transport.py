import hmac
import json
import time
from dataclasses import dataclass
from typing import Callable
from http.client import HTTPConnection
from uuid import uuid4

from django.db import transaction
from django.utils import timezone

from .models import Outbox, Stream
from .service import reconcile
from .source import Conflict, lock_sources
from .wire import GENESIS, MAX_SEQUENCE, STREAM, canonical, environment, sign


@dataclass(frozen=True)
class Profile:
    stream_id: str
    port: int
    domain: str
    environment: Callable
    lock_stream: Callable
    reconcile: Callable
    stream_model: type
    outbox_model: type


def lock_event_stream():
    lock_sources()
    return Stream.objects.select_for_update().get(pk=1)


EVENTS = Profile(STREAM, 3193, '09B', environment, lock_event_stream, reconcile, Stream, Outbox)


def sequence_digest(sequence, profile=EVENTS):
    return GENESIS if sequence == 0 else profile.outbox_model.objects.filter(sequence=sequence).values_list('digest', flat=True).first()


@transaction.atomic
def export(cursor, profile=EVENTS):
    stream = profile.lock_stream()
    profile.reconcile(stream)
    sequence = cursor['sequence']
    if (cursor['target'] > stream.sequence or sequence > stream.sequence or
            cursor['digest'] != sequence_digest(sequence, profile) or
            stream.acknowledged_digest != sequence_digest(stream.acknowledged, profile)):
        raise Conflict('Source does not cover trusted operational history.')
    entries = list(profile.outbox_model.objects.filter(sequence__gt=sequence).order_by('sequence').values_list('entry', flat=True)[:50])
    watermark = {'version': 1, 'stream': profile.stream_id, 'environment': profile.environment(), 'sequence': stream.sequence,
                 'digest': stream.digest, 'issuedAt': time.time_ns() // 1_000_000, 'suspended': getattr(stream, 'suspended', False)}
    return watermark, entries


def send(key, command, profile=EVENTS, *, timeout=5):
    nonce = str(uuid4())
    body = canonical({**command, 'environment': profile.environment(), 'nonce': nonce})
    conn = HTTPConnection('127.0.0.1', profile.port, timeout=timeout)
    try:
        conn.request('POST', '/sync', body=body, headers={'X-Publication-Mac': sign(key, profile.domain + ' request', body)})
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
    if not hmac.compare_digest(sign(key, profile.domain + ' acknowledgement', signed), wrapper['signature']):
        raise Conflict('Invalid operational acknowledgement signature.')
    ack = json.loads(signed)
    fields = {'nonce', 'environment', 'sequence', 'digest', 'quarantine', 'target'}
    if command['kind'] == 'observe':
        fields |= {'fresh', 'suspended', 'issuedAt'}
        if (type(ack.get('fresh')) is not bool or type(ack.get('suspended')) is not bool
                or (ack['fresh'] and (type(ack.get('issuedAt')) is not int or not 0 <= ack['issuedAt'] <= MAX_SEQUENCE))
                or (not ack['fresh'] and ack.get('issuedAt') is not None)):
            raise Conflict('Invalid operational observation.')
    if (set(ack) != fields
            or ack['nonce'] != nonce or ack['environment'] != profile.environment()
            or any(type(ack[field]) is not int or not 0 <= ack[field] <= MAX_SEQUENCE for field in ('sequence', 'target'))
            or type(ack['quarantine']) is not bool or ack['digest'] != sequence_digest(ack['sequence'], profile)):
        raise Conflict('Invalid operational acknowledgement.')
    return ack


def synchronize(key, profile=EVENTS):
    cursor = send(key, {'kind': 'status'}, profile)
    watermark, entries = export(cursor, profile)
    body = canonical({'watermark': watermark, 'entries': entries})
    expected = entries[-1]['sequence'] if entries else cursor['sequence']
    caught_up = expected == watermark['sequence']
    ack = send(key, {'kind': 'batch', 'reconcile': caught_up,
                     'message': {'body': body.decode(), 'mac': sign(key, profile.domain + ' batch', body)}}, profile)
    if ack['sequence'] != expected or ack['target'] != watermark['sequence'] or (caught_up and ack['quarantine']):
        raise Conflict('Operational reader did not reconcile.')
    with transaction.atomic():
        stream = profile.stream_model.objects.select_for_update().get(pk=1)
        if ack['sequence'] >= stream.acknowledged:
            stream.acknowledged = ack['sequence']
            stream.acknowledged_digest = ack['digest']
            stream.acknowledged_at = timezone.now()
            stream.save(update_fields=['acknowledged', 'acknowledged_digest', 'acknowledged_at'])
    return caught_up
