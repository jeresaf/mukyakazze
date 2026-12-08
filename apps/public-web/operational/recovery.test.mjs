import assert from 'node:assert/strict';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { canonical, ingestOperational, labels, wireDigest } from './events.ts';
import { mac } from '../demo/common.ts';
import { genesis } from '../connector/protocol.ts';
import { readWithLease } from '../connector/projection-store.ts';

test('operational stream fences gaps and repeated/boot-invalid leases', t => {
  const root = mkdtempSync(join(tmpdir(), '09b-wire-'));
  const path = join(root, 'projection'), anchor = join(root, 'anchor');
  const key = Buffer.alloc(32, 9);
  const environment = 'phase09b-test';
  let clock = { bootId: 'starting', monotonic: 1000 };
  const ingestion = ingestOperational(path, anchor, key, environment, () => clock);
  t.after(() => { ingestion.close(); rmSync(root, { recursive: true, force: true }); });
  function batch(entries, issuedAt = 1000) {
    const watermark = { stream: 'operational-events', environment, version: 1, issuedAt, suspended: false,
      sequence: entries.at(-1)?.sequence ?? 0, digest: entries.length ? wireDigest(entries.at(-1)) : genesis };
    const body = canonical({ watermark, entries });
    return { body, mac: mac(key, labels.batch, body) };
  }
  const read = () => readWithLease(path, anchor, 1000, 'operational-events', () => true, () => clock, environment);
  ingestion.ingest(batch([]), 1000, true);
  assert.equal(read(), true);
  clock = { ...clock, monotonic: 30_000 };
  ingestion.ingest(batch([]), 1000, true);
  clock = { ...clock, monotonic: 31_000 };
  assert.throws(read);
  clock = { bootId: 'different', monotonic: 50 };
  assert.throws(read);
  assert.throws(() => ingestion.ingest(batch([{ sequence: 2, previous: genesis,
    operation: { kind: 'withdraw', id: 'invented', revision: 1 } }], 1001), 1001, true));
  assert.throws(read);
});
