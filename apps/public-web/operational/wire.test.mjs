import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { authenticate, canonical, labels, wireDigest } from './events.ts';
import { mac } from '../demo/common.ts';

const fixture = JSON.parse(readFileSync(new URL('./wire-vectors.json', import.meta.url), 'utf8'));
const key = Buffer.from(fixture.key, 'hex');

test('matches Python canonical bytes, digest chain and HMAC', () => {
  assert.equal(canonical(fixture.document), fixture.canonical);
  assert.equal(wireDigest(fixture.document), fixture.documentDigest);
  assert.equal(wireDigest(fixture.document.entry), fixture.entryDigest);
  const message = authenticate(fixture.batch, fixture.mac, key, 'phase09b-vector');
  assert.equal(message.entries[0].sequence, 1);
  assert.equal(message.entries[0].previous, '0'.repeat(64));
  assert.equal(wireDigest(message.entries[0]), message.watermark.digest);
});

test('rejects wrong environments, streams, noncanonical bytes and unsafe values', () => {
  assert.throws(() => authenticate(fixture.batch, fixture.mac, key, 'phase09b-other'));
  assert.throws(() => authenticate(fixture.batch, '0'.repeat(64), key, 'phase09b-vector'));
  for (const value of [1.1, Number.MAX_SAFE_INTEGER + 1, { '1key': true }]) assert.throws(() => canonical(value));
  for (const body of [' ' + fixture.batch,
    fixture.batch.replace('operational-events', 'synthetic-events'),
    fixture.batch.replace('"version":1', '"version":2'),
    fixture.batch.replace('"kind":"withdraw"', '"kind":"unknown"')]) {
    assert.throws(() => authenticate(body, mac(key, labels.batch, body), key, 'phase09b-vector'));
  }
});
