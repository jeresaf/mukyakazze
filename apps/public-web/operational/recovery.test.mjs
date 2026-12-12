import { randomUUID } from 'node:crypto';
import { ingestOperationalMagazine, operationalStream } from '../magazine/projection.ts';
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { canonical, ingestOperational, labels, stream, wireDigest } from './events.ts';
import { mac } from '../demo/common.ts';
import { genesis } from '../connector/protocol.ts';
import { database } from '../connector/storage.ts';
import { readWithLease, trustedHead } from '../connector/projection-store.ts';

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
  clock = { ...clock, monotonic: Number.NaN };
  assert.throws(read, /Lease clock unavailable/);
  assert.throws(() => ingestion.ingest(batch([], 1001), 1001, true), /Lease clock unavailable/);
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

for (const stream of ['operational-events', 'operational-magazine']) {
  test(stream + ' rejects invalid clocks and requires fresh evidence after expiry', t => {
    const root = mkdtempSync(join(tmpdir(), 'publication-clock-'));
    const path = join(root, 'projection'), anchor = join(root, 'anchor');
    const key = Buffer.alloc(32, 7), environment = stream === 'operational-events' ? 'phase09b-clock' : 'phase09c-clock';
    const events = stream === 'operational-events';
    const create = events ? ingestOperational : ingestOperationalMagazine;
    const receiver = create(path, anchor, key, environment);
    t.after(() => { receiver.close(); rmSync(root, { recursive: true, force: true }); });
    const batch = issuedAt => {
      const watermark = { stream, environment, version: 1, issuedAt, suspended: false,
        sequence: 0, digest: genesis };
      const body = canonical({ watermark, entries: [] });
      return { body, mac: mac(key, events ? labels.batch : '09C batch', body) };
    };
    const read = now => readWithLease(path, anchor, now, stream, () => true, undefined, environment);
    receiver.ingest(batch(1000), 1000, true);
    assert.equal(read(1000), true);
    assert.throws(() => read(999));
    assert.throws(() => read(31_000));
    assert.throws(() => receiver.ingest(batch(1000), 31_000, true));
    assert.throws(() => read(Number.NaN), /Lease clock unavailable/);
    assert.throws(() => receiver.ingest(batch(32_000), Number.NaN, true), /Lease clock unavailable/);
    receiver.ingest(batch(31_001), 31_001, true);
    assert.equal(read(31_001), true);
    assert.throws(() => receiver.ingest(batch(31_000), 31_001, true));
    assert.throws(() => read(31_001));
    receiver.ingest(batch(31_002), 31_002, true);
    assert.equal(read(31_002), true);
  });
}

function eventScenario() {
  const fixture = JSON.parse(readFileSync(new URL('../fixtures/v1/public.json', import.meta.url)));
  const event = fixture.events[0];
  event.asset = null;
  const category = fixture.categories.find(row => row.slug === event.category.slug);
  return {
    stream, environment: 'phase09b-interruption', label: labels.batch, create: ingestOperational,
    publish: { kind: 'release', revision: 1, snapshot: { event, category, image: null } },
    withdraw: { kind: 'withdraw', id: event.id, revision: 1 },
    snapshot: db => db.prepare('SELECT snapshot FROM events WHERE id = ?').get(event.id).snapshot,
    verify: data => assert.equal(data.event.id, event.id),
  };
}

function magazineScenario() {
  const identity = { version: 1, id: randomUUID(), revision: randomUUID(), language: 'en' };
  const edition = {
    detail: { ...identity, slug: 'weekly-recovery', title: 'Recovery test', date: '2026-12-12',
      summary: 'Synthetic edition', events: [], download: null,
      cover: { id: randomUUID(), type: 'image/png', width: 640, height: 800, bytes: 100,
        sha256: 'a'.repeat(64), alt: 'Synthetic cover' } },
    reading: { ...identity, sections: [{ heading: 'Weekend', blocks: [{ kind: 'paragraph', text: 'Fixture' }] }] },
  };
  return {
    stream: operationalStream, environment: 'phase09c-interruption', label: '09C batch',
    create: ingestOperationalMagazine,
    publish: { kind: 'release', ordinal: 1, edition },
    withdraw: { kind: 'withdraw', ordinal: 1, revision: identity.revision },
    snapshot: db => db.prepare('SELECT snapshot FROM edition WHERE singleton = 1').get().snapshot,
    verify: data => assert.deepEqual(data, edition),
  };
}

for (const scenario of [eventScenario, magazineScenario]) {
  const { stream, environment, label, create, publish, withdraw, snapshot, verify } = scenario();
  test(stream + ' interrupted withdrawal stays unavailable across restart until signed replay', t => {
    const root = mkdtempSync(join(tmpdir(), 'withdrawal-'));
    const path = join(root, 'projection'), anchor = join(root, 'anchor');
    const key = Buffer.alloc(32, 8);
    const open = () => create(path, anchor, key, environment);
    let receiver = open();
    t.after(() => { receiver?.close(); rmSync(root, { recursive: true, force: true }); });
    function sign(entry) {
      const watermark = { stream, environment, version: 1, issuedAt: 1000 + entry.sequence,
        sequence: entry.sequence, digest: wireDigest(entry), suspended: false };
      const body = canonical({ watermark, entries: [entry] });
      return { body, mac: mac(key, label, body) };
    }
    const release = { sequence: 1, previous: genesis, operation: publish };
    const withdrawal = sign({ sequence: 2, previous: wireDigest(release), operation: withdraw });
    const read = () => readWithLease(path, anchor, 1002, stream, snapshot, undefined, environment);
    receiver.ingest(sign(release), 1001, true);
    verify(JSON.parse(read()));

    // Fail the projection transaction after the separate trusted head has advanced.
    const projection = database(path);
    try {
      projection.exec(`CREATE TRIGGER interrupt BEFORE INSERT ON applied WHEN NEW.sequence = 2
        BEGIN SELECT RAISE(ABORT, 'interrupted withdrawal'); END`);
      assert.throws(() => receiver.ingest(withdrawal, 1002, true), /could not be applied/);
      verify(JSON.parse(snapshot(projection)));
      const trust = database(anchor, true);
      try { assert.equal(trustedHead(trust).sequence, 2); } finally { trust.close(); }
      assert.throws(read, /Projection unavailable/);
      projection.exec('DROP TRIGGER interrupt');
    } finally { projection.close(); }

    receiver.close();
    receiver = undefined;
    receiver = open();
    assert.throws(read, /Projection unavailable/);
    assert.throws(() => receiver.ingest(sign(release), 1002, true), /could not be applied/);
    assert.throws(read, /Projection unavailable/);
    receiver.ingest(withdrawal, 1002, true);
    assert.equal(read(), null);
    receiver.ingest(withdrawal, 1002, true);
    assert.equal(read(), null);
  });
}
