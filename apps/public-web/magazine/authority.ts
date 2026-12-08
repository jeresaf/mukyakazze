import { randomUUID } from 'node:crypto';
import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { z } from 'zod';
import { genesis, hash, syntheticPng, type StreamBatch } from '../connector/protocol.ts';
import { database, transaction } from '../connector/storage.ts';
import { assetKey, codec, editionSchema, stream, type Edition, type Operation } from './contract.ts';
import { sha256, verifiedBytes } from './derivatives.ts';

type Identity = { role: string; active: number; generation: number };
type ActorLookup = (actor: string) => Identity | undefined;
export const actions = {
  prepare: 'preparer', approve: 'publisher', reject: 'publisher', release: 'publisher',
  withdraw: 'publisher', invalidate: 'verifier', suspend: 'emergency', resume: 'emergency',
} as const;
type Action = keyof typeof actions;
const reviews = z.strictObject({
  privacy: z.string().trim().min(1).max(150), rights: z.string().trim().min(1).max(150),
  redistribution: z.string().trim().min(1).max(150), accessibility: z.string().trim().min(1).max(150),
});
const pdf = () => Buffer.from(readFileSync(new URL('../fixtures/magazine/sample-pdf.txt', import.meta.url), 'utf8'), 'base64');
const issueId = '1ca9bd1f-3513-4064-9d42-348277dd6001';
const contributors = ['synthetic-registrar', 'synthetic-verifier'];
type Version = {
  ordinal: number; state: string; snapshot: string; binding: string; bound_digest: string; preparer: string;
  authorizer: string | null; generation: number | null; predecessor: number | null;
};
type Result = { ordinal?: number; state: string };
function deny(): never { throw new Error('Public magazine command denied or stale'); }

export function createMagazineAuthority(path: string, derivatives: string, identity: ActorLookup) {
  const db = database(path);
  db.exec(`
    CREATE TABLE IF NOT EXISTS versions (ordinal INTEGER PRIMARY KEY, state TEXT NOT NULL, snapshot TEXT NOT NULL,
      binding TEXT NOT NULL, bound_digest TEXT NOT NULL, preparer TEXT NOT NULL, authorizer TEXT, generation INTEGER, predecessor INTEGER);
    CREATE UNIQUE INDEX IF NOT EXISTS current_edition ON versions(state) WHERE state = 'released';
    CREATE TABLE IF NOT EXISTS decisions (request TEXT PRIMARY KEY, actor TEXT NOT NULL, kind TEXT NOT NULL, reason TEXT NOT NULL,
      command_digest TEXT NOT NULL, result TEXT NOT NULL, evidence TEXT NOT NULL, created INTEGER NOT NULL);
    CREATE TRIGGER IF NOT EXISTS decision_no_update BEFORE UPDATE ON decisions BEGIN SELECT RAISE(ABORT, 'Immutable decision'); END;
    CREATE TRIGGER IF NOT EXISTS decision_no_delete BEFORE DELETE ON decisions BEGIN SELECT RAISE(ABORT, 'Immutable decision'); END;
    CREATE TRIGGER IF NOT EXISTS version_binding BEFORE UPDATE OF ordinal, snapshot, binding, bound_digest, preparer, predecessor ON versions
      BEGIN SELECT RAISE(ABORT, 'Immutable magazine binding'); END;
    CREATE TABLE IF NOT EXISTS outbox (sequence INTEGER PRIMARY KEY, digest TEXT NOT NULL, entry TEXT NOT NULL);
    CREATE TRIGGER IF NOT EXISTS outbox_no_update BEFORE UPDATE ON outbox BEGIN SELECT RAISE(ABORT, 'Immutable outbox'); END;
    CREATE TRIGGER IF NOT EXISTS outbox_no_delete BEFORE DELETE ON outbox BEGIN SELECT RAISE(ABORT, 'Immutable outbox'); END;
    CREATE TABLE IF NOT EXISTS controls (singleton INTEGER PRIMARY KEY CHECK (singleton = 1), suspended INTEGER NOT NULL, source_floor INTEGER NOT NULL);
    INSERT OR IGNORE INTO controls VALUES (1, 0, 0);
  `);
  const head = () => db.prepare('SELECT sequence, digest FROM outbox ORDER BY sequence DESC LIMIT 1').get();
  const controls = () => db.prepare('SELECT suspended, source_floor FROM controls').get()!;
  const released = () => db.prepare("SELECT * FROM versions WHERE state = 'released'").get() as Version | undefined;
  const version = (ordinal: number) => db.prepare('SELECT * FROM versions WHERE ordinal = ?').get(ordinal) as Version | undefined;
  const append = (operation: Operation) => {
    const previous = head();
    const entry = { sequence: Number(previous?.sequence ?? 0) + 1, previous: String(previous?.digest ?? genesis), operation };
    db.prepare('INSERT INTO outbox VALUES (?, ?, ?)').run(entry.sequence, hash(entry), JSON.stringify(entry));
  };
  const update = (row: Version, state: string) => db.prepare('UPDATE versions SET state = ? WHERE ordinal = ?').run(state, row.ordinal);
  function evidence(request: string, actor: string, kind: string, reason: string, digest: string, result: Result, proof: unknown) {
    db.prepare('INSERT INTO decisions VALUES (?, ?, ?, ?, ?, ?, ?, ?)').run(
      request, actor, kind, reason, digest, JSON.stringify(result), JSON.stringify(proof), Date.now());
  }
  function withdraw(row: Version) {
    update(row, 'withdrawn');
    if (row.state === 'released') append({ kind: 'withdraw', ordinal: row.ordinal, revision: snapshot(row).detail.revision });
  }
  const snapshot = (row: Version) => editionSchema.parse(JSON.parse(row.snapshot));
  function verify(row: Version) {
    const edition = snapshot(row);
    const binding = JSON.parse(row.binding);
    if (row.ordinal <= Number(controls().source_floor) || hash({ edition, binding }) !== row.bound_digest) deny();
    for (const file of [edition.detail.cover, edition.detail.download]) if (file) verifiedBytes(derivatives, edition.detail, file);
    return edition;
  }
  function currentApproval(row: Version) {
    const user = row.authorizer ? identity(row.authorizer) : undefined;
    return user?.active && user.role === 'publisher' && user.generation === row.generation;
  }
  function reconcileAuthority() {
    const row = released();
    if (row && !currentApproval(row)) {
      withdraw(row);
      evidence(randomUUID(), 'synthetic-authority', 'authority-revoked', 'Public authorizer no longer current',
        row.bound_digest, { ordinal: row.ordinal, state: 'withdrawn' }, { audience: 'public', binding: row.bound_digest });
    }
  }
  function prepare(actor: string, date: string, reviewInput: unknown, includePdf: boolean) {
    const review = reviews.parse(reviewInput);
    const ordinal = Number(db.prepare('SELECT COALESCE(MAX(ordinal), 0) AS latest FROM versions').get()?.latest) + 1;
    const revision = randomUUID();
    const cover = { id: randomUUID(), type: 'image/png' as const, bytes: syntheticPng.length,
      sha256: sha256(syntheticPng), alt: 'Yellow cover for the synthetic magazine', width: 1, height: 1 };
    const pdfBytes = includePdf ? pdf() : null;
    const download = pdfBytes ? { id: randomUUID(), type: 'application/pdf' as const, bytes: pdfBytes.length, sha256: sha256(pdfBytes) } : null;
    const edition = editionSchema.parse({
      detail: { version: 1, id: issueId, revision, slug: 'synthetic-weekly', title: 'Synthetic Kampala Weekly',
        date, summary: 'An invented weekly edition for testing public magazine delivery.',
        cover, download, events: ['demo-evening'], language: 'en' },
      reading: { version: 1, id: issueId, revision, language: 'en', sections: [
        { heading: 'From the editors', blocks: [{ kind: 'paragraph', text: 'A fictional guide to a week of music and art.' }] },
        { heading: 'Around Kampala', blocks: [{ kind: 'list', items: ['Explore the public calendar', 'Discover a synthetic event'] }] },
      ] },
    });
    const inventory = [edition.detail.cover, edition.detail.download].filter(Boolean);
    const binding = { audience: 'public', editorialRevision: ordinal,
      editorialDecision: `synthetic-editorial-${ordinal}`, custodyAttempt: `synthetic-custody-${ordinal}`,
      manifest: hash(inventory), dto: hash(edition), contributors, review };
    const bound = hash({ edition, binding });
    // Write before release. A failed transaction leaves only unreachable synthetic files.
    if (edition.detail.cover) writeFileSync(join(derivatives, assetKey(edition.detail, edition.detail.cover)), syntheticPng, { flag: 'wx', mode: 0o400 });
    if (edition.detail.download && pdfBytes) writeFileSync(join(derivatives, assetKey(edition.detail, edition.detail.download)), pdfBytes, { flag: 'wx', mode: 0o400 });
    db.prepare("INSERT INTO versions VALUES (?, 'pending', ?, ?, ?, ?, NULL, NULL, ?)")
      .run(ordinal, JSON.stringify(edition), JSON.stringify(binding), bound, actor, released()?.ordinal ?? null);
    return { result: { ordinal, state: 'pending' }, proof: binding };
  }
  return {
    command(actor: string, request: string, action: Action, reason: string, input: {
      ordinal?: number; date?: string; reviews?: unknown; includePdf?: boolean;
    }): Result {
      return transaction(db, () => {
        const user = identity(actor);
        if (!user?.active || !Object.hasOwn(actions, action) || user.role !== actions[action] ||
            !z.uuid().safeParse(request).success || !reason.trim() || reason.length > 500) deny();
        const commandDigest = hash({ action, reason, input, audience: 'public' });
        const prior = db.prepare('SELECT actor, command_digest, result FROM decisions WHERE request = ?').get(request);
        if (prior) {
          if (prior.actor !== actor || prior.command_digest !== commandDigest) deny();
          return JSON.parse(prior.result as string);
        }
        reconcileAuthority();
        let result: Result;
        let proof: unknown = { audience: 'public' };
        if (action === 'prepare') {
          if (contributors.includes(actor) || !input.date) deny();
          ({ result, proof } = prepare(actor, input.date, input.reviews, input.includePdf === true));
        } else if (action === 'suspend' || action === 'resume') {
          const suspended = action === 'suspend';
          if (Boolean(controls().suspended) === suspended) deny();
          if (!suspended) {
            const current = released();
            if (current) verify(current);
          }
          db.prepare('UPDATE controls SET suspended = ?').run(Number(suspended));
          append({ kind: 'suspend', suspended });
          result = { state: suspended ? 'suspended' : 'resumed' };
        } else {
          const row = input.ordinal ? version(input.ordinal) : undefined;
          if (!row) deny();
          proof = { audience: 'public', binding: row.bound_digest, generation: user.generation };
          if (action === 'approve' || action === 'reject') {
            if (row.state !== 'pending' || actor === row.preparer || contributors.includes(actor)) deny();
            verify(row);
            const state = action === 'approve' ? 'approved' : 'rejected';
            db.prepare('UPDATE versions SET state = ?, authorizer = ?, generation = ? WHERE ordinal = ?')
              .run(state, actor, user.generation, row.ordinal);
            result = { ordinal: row.ordinal, state };
          } else if (action === 'release') {
            const current = released();
            const latest = db.prepare('SELECT MAX(ordinal) AS latest FROM versions').get()?.latest;
            if (row.state !== 'approved' || controls().suspended || !currentApproval(row) ||
                actor === row.preparer || contributors.includes(actor) || latest !== row.ordinal ||
                (current?.ordinal ?? null) !== row.predecessor) deny();
            const edition = verify(row);
            if (current) {
              update(current, 'superseded');
              evidence(randomUUID(), actor, 'supersede', reason, current.bound_digest,
                { ordinal: current.ordinal, state: 'superseded' }, { audience: 'public', replacement: row.ordinal });
            }
            update(row, 'released');
            append({ kind: 'release', ordinal: row.ordinal, edition });
            result = { ordinal: row.ordinal, state: 'released' };
          } else if (action === 'invalidate') {
            db.prepare('UPDATE controls SET source_floor = MAX(source_floor, ?)').run(row.ordinal);
            const current = released();
            if (current && current.ordinal <= row.ordinal) withdraw(current);
            result = { ordinal: row.ordinal, state: 'invalidated' };
          } else {
            if (!['pending', 'approved', 'released'].includes(row.state)) deny();
            withdraw(row);
            result = { ordinal: row.ordinal, state: 'withdrawn' };
          }
        }
        evidence(request, actor, action, reason, commandDigest, result, proof);
        return result;
      });
    },
    export(after: number, key: Buffer, now = Date.now()) {
      return transaction(db, () => {
        reconcileAuthority();
        const latest = head();
        const sequence = Number(latest?.sequence ?? 0);
        if (!Number.isSafeInteger(after) || after < 0 || after > sequence) deny();
        const entries: StreamBatch<Operation>['entries'] = db.prepare('SELECT entry FROM outbox WHERE sequence > ? ORDER BY sequence LIMIT 50')
          .all(after).map(row => JSON.parse(row.entry as string));
        return codec.seal({ watermark: { version: 1, stream, sequence, digest: String(latest?.digest ?? genesis),
          issuedAt: now, suspended: Boolean(controls().suspended) }, entries }, key);
      });
    },
    sequenceDigest(sequence: number) {
      return sequence === 0 ? genesis : db.prepare('SELECT digest FROM outbox WHERE sequence = ?').get(sequence)?.digest ?? null;
    },
    dashboard() {
      return { sequence: Number(head()?.sequence ?? 0), suspended: Boolean(controls().suspended),
        versions: db.prepare('SELECT ordinal, state, snapshot, binding, bound_digest FROM versions ORDER BY ordinal DESC').all(),
        decisions: db.prepare('SELECT actor, kind, reason, result FROM decisions ORDER BY rowid DESC LIMIT 50').all() };
    },
    close: () => db.close(),
  };
}
