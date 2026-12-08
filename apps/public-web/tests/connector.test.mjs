import assert from 'node:assert/strict';
import { copyFileSync, mkdtempSync, readFileSync, readdirSync, rmSync } from 'node:fs';
import { resolve, join } from 'node:path';
import { networkInterfaces, tmpdir } from 'node:os';
import { randomBytes } from 'node:crypto';
import { spawn, execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { setTimeout as delay } from 'node:timers/promises';
import { test } from 'node:test';
import { crc32, inflateSync } from 'node:zlib';
import { createAuthority } from '../connector/authority.ts';
import { createIngestion } from '../connector/ingestion.ts';
import { readProjection } from '../connector/projection-store.ts';
import { assetDigest, authenticate, genesis, hash, leaseMs, seal, syntheticPng, withdrawalObjectiveMs } from '../connector/protocol.ts';
import { database } from '../connector/storage.ts';

const actor = role => `synthetic-${role}`;
const secret = 'PRIVATE_08C_CONTACT_AND_EDITORIAL_NOTE';
const fixture = JSON.parse(readFileSync(new URL('../fixtures/v1/public.json', import.meta.url)));
const deps = { event: 1, occurrence: 1, category: 1, venue: 1, organizer: 1, price: 1, media: 1 };

function scenario(t, sampleClock) {
  const dir = mkdtempSync(join(tmpdir(), 'public-08c-'));
  const source = join(dir, 'source.sqlite');
  const projection = join(dir, 'projection.sqlite');
  const anchor = join(dir, 'anchor.sqlite');
  const key = randomBytes(32);
  const authority = createAuthority(source);
  const ingestion = createIngestion(projection, anchor, key, sampleClock);
  t.after(() => {
    ingestion.close();
    authority.close();
    rmSync(dir, { force: true, recursive: true });
  });

  for (const role of ['registrar', 'verifier', 'preparer', 'publisher', 'emergency']) {
    authority.setSyntheticStaff(actor(role), role, true);
  }
  authority.setSyntheticStaff(actor('publisher-two'), 'publisher', true);
  const event = structuredClone(fixture.events[0]);
  event.asset = { src: `/api/public/v1/assets/${event.id}/1/${assetDigest}`, alt: 'Synthetic test image', width: 1, height: 1, type: 'image/png' };
  const snapshot = { event, category: fixture.categories.find(category => category.slug === event.category.slug) };
  let serial = 0;
  const command = (role, kind, fields = {}, request = `request-${++serial}`) =>
    authority.command(actor(role), request, 'Synthetic review', { kind, ...fields });
  const register = (publicDraft = snapshot) => command('registrar', 'register', { id: event.id, publicDraft, dependencies: deps, privateRecord: secret });
  const verify = (generation = 1) => command('verifier', 'verify', { id: event.id, generation });
  const request = (generation = 1) => command('preparer', 'request', { id: event.id, generation, mediaRights: 'Synthetic derivative reviewed' });
  const decide = (kind, revision = 1) => command('publisher', kind, { id: event.id, revision });
  const publish = () => { register(); verify(); request(); decide('approve'); decide('release'); };
  const read = now => readProjection(projection, anchor, now, sampleClock);
  const sync = (after, now, reconcile = false) => ingestion.ingest(authority.export(after, key, now), now, reconcile);
  return { dir, source, projection, anchor, key, authority, ingestion, event, snapshot, command, register, verify, request, decide, publish, read, sync };
}

test('requires verified content, current independent staff, explicit approval, and reviewed fields', t => {
  const s = scenario(t);
  const malformed = structuredClone(s.snapshot);
  malformed.event.venue.contactEmail = secret;
  assert.throws(() => s.register(malformed));
  s.register();
  assert.throws(() => s.command('verifier', 'verify', {
    id: s.event.id, generation: 1, publicDraft: s.snapshot, dependencies: deps, privateRecord: secret,
  }));
  assert.throws(() => s.request());
  assert.throws(() => s.command('publisher', 'verify', { id: s.event.id, generation: 1 }));
  s.verify();
  assert.throws(() => s.command('preparer', 'request', { id: s.event.id, generation: 1 }));
  s.request();
  s.authority.setSyntheticStaff(actor('preparer'), 'publisher', true);
  assert.throws(() => s.command('preparer', 'approve', { id: s.event.id, revision: 1 }));
  assert.throws(() => s.decide('release'));
  s.decide('reject');
  assert.throws(() => s.decide('approve'));
  s.authority.setSyntheticStaff(actor('preparer'), 'preparer', true);
  s.request();
  s.decide('approve', 2);
  s.authority.setSyntheticStaff(actor('publisher'), 'publisher', false);
  assert.throws(() => s.command('publisher-two', 'release', { id: s.event.id, revision: 2 }));
  const now = Date.now();
  s.sync(0, now, true);
  assert.deepEqual(s.read(now), []);
});

test('commits release and withdrawal, rejects stale revisions and conflicting replay, and fences restores', t => {
  const s = scenario(t);
  s.publish();
  const now = Date.now();
  assert.throws(() => s.read(now));
  const first = s.authority.export(0, s.key, now);
  const entry = authenticate(first.body, first.mac, s.key).entries[0];
  assert.throws(() => s.ingestion.ingest({ ...first, mac: 'a'.repeat(64) }, now));
  assert.equal(s.ingestion.ingest(first, now, true).sequence, 1);
  assert.equal(s.ingestion.ingest(first, now).sequence, 1);
  assert.equal(s.read(now).length, 1);
  assert.throws(() => s.read(now + leaseMs));
  const backup = join(s.dir, 'old.sqlite');
  copyFileSync(s.projection, backup);
  s.decide('withdraw');
  assert.throws(() => s.request());
  assert.throws(() => s.decide('release'));
  const delta = s.authority.export(1, s.key, now + 1);
  const batch = authenticate(delta.body, delta.mac, s.key);
  const gap = seal({ watermark: batch.watermark, entries: [] }, s.key);
  assert.throws(() => s.ingestion.ingest(gap, now + 1));
  assert.throws(() => s.read(now + 1));
  assert.equal(s.ingestion.ingest(delta, now + 1, true).sequence, 2);
  assert.deepEqual(s.read(now + 1), []);
  assert.throws(() => readProjection(backup, s.anchor, now + 1));
  const restored = createIngestion(backup, s.anchor, s.key);
  try {
    restored.quarantine();
    assert.throws(() => readProjection(backup, s.anchor, now + 1));
    restored.ingest(delta, now + 1, true);
    assert.deepEqual(readProjection(backup, s.anchor, now + 1), []);
  } finally { restored.close(); }
  assert.throws(() => s.ingestion.ingest(first, now + 1));
  assert.throws(() => s.read(now + 1));
  assert.equal(s.sync(2, now + 2, true).sequence, 2);
  assert.deepEqual(s.read(now + 2), []);
  const conflicting = { ...entry, previous: 'f'.repeat(64) };
  assert.throws(() => s.ingestion.ingest(seal({ watermark: batch.watermark, entries: [conflicting] }, s.key), now + 1));
  const resurrected = { ...entry, sequence: 3, previous: batch.watermark.digest };
  const malicious = seal({ watermark: { ...batch.watermark, sequence: 3, digest: hash(resurrected), issuedAt: now + 3 }, entries: [resurrected] }, s.key);
  assert.throws(() => s.ingestion.ingest(malicious, now + 3));
  assert.throws(() => s.read(now + 3));
});

test('pins dependency changes, invalidates permission changes and suspends public serving', t => {
  const s = scenario(t);
  s.publish();
  const now = Date.now();
  s.sync(0, now, true);
  s.command('emergency', 'suspend');
  s.sync(1, now + 1);
  assert.throws(() => s.read(now + 1));
  s.command('emergency', 'resume');
  s.sync(2, now + 2);
  assert.equal(s.read(now + 2).length, 1);
  const fields = { id: s.event.id, publicDraft: s.snapshot, dependencies: { ...deps, venue: 2 }, privateRecord: secret };
  s.command('registrar', 'revise', fields);
  s.sync(3, now + 3);
  assert.deepEqual(s.read(now + 3), []);
  assert.throws(() => s.verify(1));
  s.verify(2);
  s.request(2);
  s.decide('approve', 2);
  s.decide('release', 2);
  s.sync(4, now + 4);
  assert.match(s.read(now + 4)[0].event.asset.src, /\/2\//);
  s.authority.setSyntheticStaff(actor('publisher'), 'publisher', false);
  s.sync(5, now + 5);
  assert.deepEqual(s.read(now + 5), []);
});

test('uses serialized transactions for competing release and withdrawal', async t => {
  const s = scenario(t);
  s.register(); s.verify(); s.request(); s.decide('approve');
  const run = promisify(execFile);
  const script = `import {createAuthority} from './connector/authority.ts';
    const a = createAuthority(process.argv[1]);
    try { a.command('synthetic-publisher', process.argv[2], 'Concurrent synthetic review',
      {id: process.argv[3], revision: 1, kind: process.argv[2]});
    } catch (error) { if (process.argv[2] !== 'release' || !error.message.includes('denied or stale')) throw error; }
    finally { a.close(); }`;
  await Promise.all(['release', 'withdraw'].map(kind =>
    run(process.execPath, ['--experimental-strip-types', '--input-type=module', '-e', script, s.source, kind, s.event.id])));
  const now = Date.now();
  s.sync(0, now, true);
  assert.deepEqual(s.read(now), []);
  const db = database(s.source, true);
  try {
    assert.equal(db.prepare('SELECT state FROM candidate').get().state, 'withdrawn');
    assert.throws(() => db.exec('DELETE FROM evidence'));
  } finally { db.close(); }
});

test('checks idempotency and atomic rollback for malformed authenticated batches', t => {
  const s = scenario(t);
  const args = { id: s.event.id, publicDraft: s.snapshot, dependencies: deps, privateRecord: secret };
  const first = s.command('registrar', 'register', args, 'same-request');
  assert.deepEqual(s.command('registrar', 'register', args, 'same-request'), first);
  assert.throws(() => s.command('registrar', 'register', { ...args, privateRecord: 'different' }, 'same-request'));
  s.verify(); s.request(); s.decide('approve'); s.decide('release');
  const now = Date.now();
  const message = s.authority.export(0, s.key, now);
  const valid = authenticate(message.body, message.mac, s.key);
  assert.equal(valid.entries[0].previous, genesis);
  assert.ok(!JSON.stringify(valid).includes(secret));
  const invalid = { sequence: 3, previous: valid.watermark.digest, operation: { kind: 'suspend', suspended: true } };
  assert.throws(() => s.ingestion.ingest(seal({
    watermark: { ...valid.watermark, sequence: 3, digest: hash(invalid), suspended: true },
    entries: [...valid.entries, invalid],
  }, s.key), now));
  const db = database(s.projection, true);
  try {
    assert.equal(db.prepare('SELECT COUNT(*) AS count FROM events').get().count, 0);
  } finally { db.close(); }
});

test('serves only the projection and invalidates HTTP, metadata, calendar, search and assets', {
  skip: process.env.PUBLIC_WEB_CONNECTOR_HTTP !== '1',
}, async t => {
  const s = scenario(t);
  const published = structuredClone(s.snapshot);
  published.event.startsAt = '2026-12-20T19:00:00+03:00';
  published.event.endsAt = null;
  published.event.description = '<script>synthetic-malicious-marker</script>';
  s.register(published); s.verify(); s.request(); s.decide('approve'); s.decide('release');
  const logs = [];
  const child = spawn(process.execPath, ['node_modules/next/dist/bin/next', 'start', '-H', '127.0.0.1', '-p', '3081'], {
    env: { PATH: process.env.PATH, NEXT_TELEMETRY_DISABLED: '1', PUBLIC_WEB_MODE: 'synthetic-projection',
      PUBLIC_WEB_PROJECTION: s.projection, PUBLIC_WEB_ANCHOR: s.anchor },
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  child.stdout.on('data', chunk => logs.push(chunk.toString()));
  child.stderr.on('data', chunk => logs.push(chunk.toString()));
  const exited = new Promise(resolve => child.once('exit', resolve));
  const base = 'http://127.0.0.1:3081';
  try {
    for (let attempt = 0; attempt < 40; attempt++) {
      if (child.exitCode !== null) assert.fail(logs.join(''));
      if (await fetch(`${base}/about`).catch(() => null)) break;
      await delay(250);
    }
    if (process.env.PUBLIC_WEB_ISOLATED === '1') {
      await assert.rejects(fetch('http://127.0.0.1:8081', { signal: AbortSignal.timeout(1000) }));
      assert.deepEqual(Object.keys(networkInterfaces()), ['lo']);
    }
    const now = Date.now();
    s.sync(0, now, true);
    const slug = s.event.slug;
    const range = 'from=2026-12-20&to=2026-12-21';
    const assets = published.event.asset.src;
    const get = async (path, status) => {
      const response = await fetch(base + path);
      assert.equal(response.status, status, path);
      assert.match(response.headers.get('cache-control'), /no-store/);
      const body = await response.text();
      assert.ok(!body.includes(secret), path);
      return body;
    };
    const detail = await get(`/events/${slug}`, 200);
    assert.match(detail, /synthetic-malicious-marker/);
    assert.ok(!detail.includes('<script>synthetic-malicious-marker</script>'));
    const list = `/api/public/v1/events?${range}&q=synthetic-malicious-marker`;
    assert.equal(JSON.parse(await get(list, 200)).events.length, 1);
    await get('/calendar?month=2026-12', 200);
    const image = await fetch(base + assets);
    assert.equal(image.status, 200);
    const bytes = Buffer.from(await image.arrayBuffer());
    assert.deepEqual(bytes, syntheticPng);
    assert.equal(bytes.readUInt32BE(16), 1);
    assert.equal(bytes.readUInt32BE(20), 1);
    for (let offset = 8; offset < bytes.length;) {
      const length = bytes.readUInt32BE(offset);
      const end = offset + 8 + length;
      assert.equal(crc32(bytes.subarray(offset + 4, end)), bytes.readUInt32BE(end));
      if (bytes.toString('ascii', offset + 4, offset + 8) === 'IDAT') {
        assert.equal(inflateSync(bytes.subarray(offset + 8, end)).length, 4);
      }
      offset = end + 4;
    }
    await get(assets.replace(assetDigest, 'a'.repeat(64)), 404);
    const withdrawnAt = Date.now();
    s.decide('withdraw');
    s.sync(1, Date.now());
    await get(assets, 404);
    const unavailable = await get(`/events/${slug}`, 404);
    assert.ok(!unavailable.includes('synthetic-malicious-marker'));
    assert.equal(JSON.parse(await get(list, 200)).events.length, 0);
    assert.ok(!(await get('/calendar?month=2026-12', 200)).includes(slug));
    assert.ok(Date.now() - withdrawnAt < withdrawalObjectiveMs);
    s.ingestion.quarantine();
    for (const path of [assets, `/events/${slug}`, list, '/calendar?month=2026-12']) await get(path, 503);
    assert.ok(!logs.join('').includes(secret));
    const build = resolve('.next');
    for (const name of readdirSync(build, { recursive: true })) {
      if (/\.(?:js|json|html|map)$/.test(name)) assert.ok(!readFileSync(join(build, name)).includes(secret), name);
    }
  } finally {
    child.kill('SIGTERM');
    await exited;
  }
});

test('supersedes approved public copy atomically and requires new approval for a new revision', t => {
  const s = scenario(t);
  s.publish();
  const now = Date.now();
  s.sync(0, now, true);
  const change = { id: s.event.id, generation: 1, mediaRights: 'Synthetic derivative reviewed',
    publicCopy: { title: 'Corrected synthetic title', description: 'Corrected public copy' } };
  s.command('preparer', 'request', change);
  assert.throws(() => s.decide('release', 2));
  assert.equal(s.read(now)[0].event.title, s.event.title);
  s.decide('approve', 2);
  s.decide('release', 2);
  s.sync(1, now + 1);
  assert.equal(s.read(now + 1)[0].event.title, change.publicCopy.title);
  assert.throws(() => s.decide('release', 1));
  assert.throws(() => s.command('preparer', 'request', { ...change, publicCopy: {
    title: s.event.title, description: s.event.description,
  } }));
  s.decide('withdraw', 2);
  assert.throws(() => s.command('preparer', 'request', change));
});

test('withdrawal fences an approved replacement and cancellation requires new verification', t => {
  const s = scenario(t);
  s.publish();
  s.command('preparer', 'request', { id: s.event.id, generation: 1, mediaRights: 'Synthetic rights',
    publicCopy: { title: 'Replacement awaiting release', description: 'Synthetic update' } });
  s.decide('approve', 2);
  s.decide('withdraw');
  assert.throws(() => s.decide('release', 2));
  s.command('registrar', 'revise', { id: s.event.id, publicDraft: s.snapshot, dependencies: { ...deps, occurrence: 2 },
    privateRecord: secret, cancelled: true });
  assert.throws(() => s.verify(2));
  const now = Date.now();
  s.sync(0, now, true);
  assert.deepEqual(s.read(now), []);
});

test('keeps a partially applied batch unavailable until the full watermark is reached', t => {
  const s = scenario(t);
  const now = Date.now();
  for (let step = 0; step < 52; step++) s.command('emergency', step % 2 ? 'resume' : 'suspend');
  assert.deepEqual(s.sync(0, now), { sequence: 50, caughtUp: false, quarantined: true });
  assert.throws(() => s.read(now));
  assert.deepEqual(s.sync(50, now, true), { sequence: 52, caughtUp: true, quarantined: false });
  assert.deepEqual(s.read(now), []);
});

test('binds lease freshness to the boot and never renews the monotonic deadline through replay', t => {
  const clock = { bootId: 'before-restart', monotonic: 1000 };
  const s = scenario(t, () => clock);
  s.publish();
  const now = Date.now();
  const first = s.authority.export(0, s.key, now);
  s.ingestion.ingest(first, now, true);
  assert.equal(s.read(now + 1).length, 1);
  clock.monotonic += leaseMs - 100;
  // Even a wall clock running behind or a duplicate request cannot extend the lease.
  s.ingestion.ingest(first, now + 10);
  clock.monotonic += 100;
  assert.throws(() => s.read(now + 10));
  s.sync(1, now + 11, true);
  assert.equal(s.read(now + 11).length, 1);
  clock.bootId = 'after-restart';
  clock.monotonic = 100;
  assert.throws(() => s.read(now + 12));
  s.sync(1, now + 12, true);
  assert.equal(s.read(now + 12).length, 1);
});
