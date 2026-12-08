import assert from 'node:assert/strict';
import { randomBytes, randomUUID } from 'node:crypto';
import { chmodSync, mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, unlinkSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { createMagazineAuthority } from './authority.ts';
import { createMagazineIngestion, readMagazineProjection } from './projection.ts';
import { assetKey, assetRoute, codec } from './contract.ts';
import { verifiedBytes } from './derivatives.ts';
import { deliverEditionAsset } from './delivery.ts';
import { genesis } from '../connector/protocol.ts';
import { backup } from 'node:sqlite';
import { database } from '../connector/storage.ts';

const review = { privacy: 'synthetic', rights: 'synthetic', redistribution: 'synthetic', accessibility: 'HTML review' };

function setup(t) {
  const root = mkdtempSync(join(tmpdir(), 'magazine-08e-'));
  const source = join(root, 'source');
  const projection = join(root, 'projection');
  const anchor = join(root, 'anchor');
  const derivatives = join(root, 'derivatives');
  mkdirSync(derivatives);
  const key = randomBytes(32);
  const staff = new Map(['preparer', 'publisher', 'emergency', 'verifier'].map(role => [role, { role, generation: 1, active: 1 }]));
  const authority = createMagazineAuthority(source, derivatives, actor => staff.get(actor));
  const ingestion = createMagazineIngestion(projection, anchor, key);
  t.after(() => { ingestion.close(); authority.close(); rmSync(root, { recursive: true, force: true }); });
  const command = (role, action, input = {}, request = randomUUID()) =>
    authority.command(role, request, action, 'Synthetic review', input);
  const prepare = () => command('preparer', 'prepare', { date: '2026-12-07', reviews: review, includePdf: true }).ordinal;
  const publish = () => {
    const ordinal = prepare();
    command('publisher', 'approve', { ordinal });
    command('publisher', 'release', { ordinal });
    return ordinal;
  };
  const sync = (after, now) => ingestion.ingest(authority.export(after, key, now), now, true);
  const read = now => readMagazineProjection(projection, anchor, now);
  return { root, source, projection, anchor, derivatives, key, staff, command, prepare, publish, sync, read, authority, ingestion };
}

test('requires independent current public approval and exact editorial version', t => {
  const s = setup(t);
  const ordinal = s.prepare();
  assert.throws(() => s.command('publisher', 'grant-recipient', { ordinal }));
  assert.throws(() => s.command('publisher', 'release', { ordinal }));
  s.staff.set('preparer', { role: 'publisher', generation: 2, active: 1 });
  assert.throws(() => s.command('preparer', 'approve', { ordinal }));
  s.command('publisher', 'approve', { ordinal });
  s.staff.get('publisher').generation++;
  assert.throws(() => s.command('publisher', 'release', { ordinal }));
  s.command('verifier', 'invalidate', { ordinal });
  assert.throws(() => s.command('publisher', 'release', { ordinal }));
  const now = Date.now();
  s.sync(0, now);
  assert.equal(s.read(now), null);
});

test('supersedes, suspends, revokes and fences older restores', async t => {
  const s = setup(t);
  const now = Date.now();
  const first = s.publish();
  s.sync(0, now);
  const previous = s.read(now);
  assert.ok(previous);
  assert.equal(previous.detail.language, 'en');
  const obsolete = join(s.root, 'obsolete');
  const db = database(s.projection, true);
  try { await backup(db, obsolete); } finally { db.close(); }
  const next = s.publish();
  assert.equal(next, first + 1);
  s.sync(1, now + 1);
  assert.notEqual(s.read(now + 1).detail.revision, previous.detail.revision);
  assert.throws(() => readMagazineProjection(obsolete, s.anchor, now + 1));
  s.command('emergency', 'suspend');
  s.sync(2, now + 2);
  assert.throws(() => s.read(now + 2));
  s.command('emergency', 'resume');
  s.sync(3, now + 3);
  assert.ok(s.read(now + 3));
  s.staff.get('publisher').active = 0;
  s.sync(4, now + 4);
  assert.equal(s.read(now + 4), null);
  assert.throws(() => readMagazineProjection(obsolete, s.anchor, now + 4));
});

test('replays exact messages, rejects gaps and conflicting payloads, and preserves tombstones', t => {
  const s = setup(t);
  const ordinal = s.publish();
  const now = Date.now();
  const first = s.authority.export(0, s.key, now);
  assert.throws(() => s.ingestion.ingest({ body: first.body, mac: 'f'.repeat(64) }, now));
  const batch = codec.authenticate(first.body, first.mac, s.key);
  assert.throws(() => s.ingestion.ingest(codec.seal({ ...batch, entries: [] }, s.key), now));
  s.ingestion.ingest(first, now, true);
  s.ingestion.ingest(first, now);
  assert.throws(() => s.ingestion.ingest(codec.seal({ ...batch, entries: [{ ...batch.entries[0], previous: 'f'.repeat(64) }] }, s.key), now));
  s.ingestion.ingest(first, now, true);
  const edition = s.read(now);
  s.command('publisher', 'withdraw', { ordinal });
  s.sync(1, now + 1);
  assert.equal(s.read(now + 1), null);
  const stale = { sequence: 3, previous: genesis, operation: { kind: 'release', ordinal, edition } };
  assert.throws(() => s.ingestion.ingest(codec.seal({ watermark: { ...batch.watermark, sequence: 3, issuedAt: now + 2 }, entries: [stale] }, s.key), now + 2));
  assert.throws(() => s.read(now + 2));
});

test('checks byte integrity, length, type, traversal, and stream admission and cleanup', async t => {
  const s = setup(t);
  const ordinal = s.publish();
  const now = Date.now();
  s.sync(0, now);
  const { detail } = s.read(now);
  const file = detail.download;
  const path = join(s.derivatives, assetKey(detail, file));
  const original = readFileSync(path);
  const hit = () => new Request('http://localhost' + assetRoute(detail, file));
  const parts = [detail.id, detail.revision, file.id];
  for (const [name, value] of Object.entries({ PUBLIC_WEB_MODE: 'synthetic-projection',
    PUBLIC_WEB_MAGAZINE_PROJECTION: s.projection, PUBLIC_WEB_MAGAZINE_ANCHOR: s.anchor,
    PUBLIC_WEB_MAGAZINE_DERIVATIVES: s.derivatives })) {
    const before = process.env[name];
    process.env[name] = value;
    t.after(() => { if (before === undefined) delete process.env[name]; else process.env[name] = before; });
  }
  assert.equal(deliverEditionAsset(new Request(hit(), { headers: { range: 'bytes=0-4' } }), parts).status, 416);
  assert.equal(deliverEditionAsset(hit(), ['..', ...parts.slice(1)]).status, 404);
  assert.throws(() => verifiedBytes(s.derivatives, detail, { ...file, bytes: file.bytes + 1 }));
  assert.throws(() => verifiedBytes(s.derivatives, detail, { ...file, type: 'image/png' }));
  chmodSync(path, 0o600);
  writeFileSync(path, Buffer.alloc(original.length, 1));
  assert.equal(deliverEditionAsset(hit(), parts).status, 404);
  unlinkSync(path);
  const elsewhere = join(s.root, 'substitute');
  writeFileSync(elsewhere, original);
  symlinkSync(elsewhere, path);
  assert.equal(deliverEditionAsset(hit(), parts).status, 404);
  unlinkSync(path);
  writeFileSync(path, original);
  const controller = new AbortController();
  const admitted = deliverEditionAsset(new Request(hit(), { signal: controller.signal }), parts);
  const second = deliverEditionAsset(hit(), parts);
  const third = deliverEditionAsset(hit(), parts, 'other');
  const fourth = deliverEditionAsset(hit(), parts, 'other');
  assert.equal(deliverEditionAsset(hit(), parts).status, 429);
  assert.equal(deliverEditionAsset(hit(), parts, 'third').status, 429);
  controller.abort();
  await assert.rejects(admitted.arrayBuffer());
  assert.equal(deliverEditionAsset(new Request(hit(), { method: 'HEAD' }), parts).status, 200);
  await third.body.cancel();
  await fourth.body.cancel();
  s.command('publisher', 'withdraw', { ordinal });
  s.sync(1, now + 1);
  assert.equal(deliverEditionAsset(hit(), parts).status, 404);
  assert.deepEqual(Buffer.from(await second.arrayBuffer()), original);
});
