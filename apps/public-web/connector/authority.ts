import { z } from 'zod';
import { detailSchema } from '../lib/contract.ts';
import { database, transaction } from './storage.ts';
import { assetDigest, genesis, hash, seal, snapshotSchema, type Entry, type Operation, type Snapshot } from './protocol.ts';

type Role = 'registrar' | 'verifier' | 'preparer' | 'publisher' | 'emergency';
type Staff = { role: Role; generation: number; active: number };
type Source = {
  id: string; slug: string; registrar: string; verifier: string | null;
  generation: number; verifier_generation: number | null; cancelled: number; revisions: string; draft: string; private_record: string;
};
type Candidate = {
  event_id: string; revision: number; source_generation: number; revisions: string;
  snapshot: string; digest: string; preparer: string; state: string;
  approver: string | null; authority_generation: number | null; replaces: number | null;
};
const counter = z.number().int().positive().max(Number.MAX_SAFE_INTEGER);
const id = detailSchema.shape.id;
const dependencySchema = z.strictObject({
  event: counter, occurrence: counter, category: counter, venue: counter,
  organizer: counter, price: counter, media: counter,
});
type Dependencies = z.infer<typeof dependencySchema>;
const commandSchema = z.discriminatedUnion('kind', [
  z.strictObject({ kind: z.enum(['register', 'revise']), id, publicDraft: snapshotSchema,
    dependencies: dependencySchema, privateRecord: z.string().max(16_000), cancelled: z.boolean().optional() }),
  z.strictObject({ kind: z.literal('verify'), id, generation: counter }),
  z.strictObject({ kind: z.literal('request'), id, generation: counter, mediaRights: z.string().max(500).optional(),
    publicCopy: z.strictObject({ title: z.string().min(1).max(160), description: z.string().min(1).max(2800) }).optional() }),
  z.strictObject({ kind: z.enum(['approve', 'reject', 'release', 'withdraw']), id, revision: counter }),
  z.strictObject({ kind: z.enum(['suspend', 'resume']) }),
]);
type Command = z.infer<typeof commandSchema>;

const roles = {
  register: 'registrar', revise: 'registrar', verify: 'verifier', request: 'preparer',
  approve: 'publisher', reject: 'publisher', release: 'publisher', withdraw: 'publisher',
  suspend: 'emergency', resume: 'emergency',
} as const;
const dependencyNames = ['event', 'occurrence', 'category', 'venue', 'organizer', 'price', 'media'] as const;

function refuse(): never {
  throw new Error('Publication command denied or stale');
}

export function createAuthority(path: string) {
  const db = database(path);
  db.exec(`
    CREATE TABLE IF NOT EXISTS staff (id TEXT PRIMARY KEY, role TEXT NOT NULL, generation INTEGER NOT NULL, active INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS source (id TEXT PRIMARY KEY, slug TEXT NOT NULL UNIQUE, registrar TEXT NOT NULL, verifier TEXT,
      generation INTEGER NOT NULL, verifier_generation INTEGER, cancelled INTEGER NOT NULL, revisions TEXT NOT NULL, draft TEXT NOT NULL, private_record TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS candidate (
      event_id TEXT REFERENCES source(id), revision INTEGER, source_generation INTEGER NOT NULL, revisions TEXT NOT NULL,
      snapshot TEXT NOT NULL, digest TEXT NOT NULL, preparer TEXT NOT NULL, state TEXT NOT NULL,
      approver TEXT, authority_generation INTEGER, replaces INTEGER, PRIMARY KEY (event_id, revision));
    CREATE UNIQUE INDEX IF NOT EXISTS one_active ON candidate(event_id) WHERE state = 'published';
    CREATE TRIGGER IF NOT EXISTS candidate_snapshot_immutable BEFORE UPDATE OF
      event_id, revision, source_generation, revisions, snapshot, digest, preparer, replaces ON candidate
      BEGIN SELECT RAISE(ABORT, 'Immutable publication snapshot'); END;
    CREATE TABLE IF NOT EXISTS evidence (request TEXT PRIMARY KEY, actor TEXT NOT NULL, command_digest TEXT NOT NULL,
      kind TEXT NOT NULL, target TEXT, reason TEXT NOT NULL, result TEXT NOT NULL, recorded_at INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS outbox (sequence INTEGER PRIMARY KEY, digest TEXT NOT NULL, entry TEXT NOT NULL);
    CREATE TRIGGER IF NOT EXISTS evidence_no_update BEFORE UPDATE ON evidence BEGIN SELECT RAISE(ABORT, 'Immutable evidence'); END;
    CREATE TRIGGER IF NOT EXISTS evidence_no_delete BEFORE DELETE ON evidence BEGIN SELECT RAISE(ABORT, 'Immutable evidence'); END;
    CREATE TRIGGER IF NOT EXISTS outbox_no_update BEFORE UPDATE ON outbox BEGIN SELECT RAISE(ABORT, 'Immutable outbox'); END;
    CREATE TRIGGER IF NOT EXISTS outbox_no_delete BEFORE DELETE ON outbox BEGIN SELECT RAISE(ABORT, 'Immutable outbox'); END;
    CREATE TABLE IF NOT EXISTS controls (singleton INTEGER PRIMARY KEY CHECK (singleton = 1), suspended INTEGER NOT NULL);
    INSERT OR IGNORE INTO controls VALUES (1, 0);
  `);

  const staff = (actor: string) => db.prepare('SELECT * FROM staff WHERE id = ?').get(actor) as Staff | undefined;
  const head = () => db.prepare('SELECT sequence, digest FROM outbox ORDER BY sequence DESC LIMIT 1').get() as
    { sequence: number; digest: string } | undefined;
  const suspended = () => Boolean(db.prepare('SELECT suspended FROM controls').get()?.suspended);

  function append(operation: Operation) {
    const previous = head();
    const entry: Entry = { sequence: (previous?.sequence ?? 0) + 1, previous: previous?.digest ?? genesis, operation };
    db.prepare('INSERT INTO outbox VALUES (?, ?, ?)').run(entry.sequence, hash(entry), JSON.stringify(entry));
  }

  function invalidate(eventId: string, revision: number) {
    db.prepare("UPDATE candidate SET state = 'withdrawn' WHERE event_id = ? AND revision = ?").run(eventId, revision);
    append({ kind: 'withdraw', id: eventId, revision });
  }

  function setSyntheticStaff(actor: string, role: Role, active: boolean) {
    // An offline fixture capability, deliberately absent from public or admin routes.
    if (!actor.startsWith('synthetic-') || !Object.values(roles).includes(role)) refuse();
    return transaction(db, () => {
      const previous = staff(actor);
      if (previous?.role === role && Boolean(previous.active) === active) return;
      db.prepare(`INSERT INTO staff VALUES (?, ?, 1, ?) ON CONFLICT(id)
        DO UPDATE SET role = excluded.role, active = excluded.active, generation = generation + 1`).run(actor, role, Number(active));
      const invalid = db.prepare("SELECT event_id, revision FROM candidate WHERE (approver = ? OR event_id IN (SELECT id FROM source WHERE verifier = ?)) AND state = 'published'").all(actor, actor);
      for (const row of invalid) invalidate(row.event_id as string, row.revision as number);
    });
  }

  function verified(source: Source) {
    const verifier = source.verifier ? staff(source.verifier) : undefined;
    return verifier?.active && verifier.role === 'verifier' && verifier.generation === source.verifier_generation;
  }

  function execute(actor: string, current: Staff, command: Command) {
    if (!('id' in command)) {
      const next = command.kind === 'suspend';
      if (next === suspended()) refuse();
      db.prepare('UPDATE controls SET suspended = ?').run(Number(next));
      append({ kind: 'suspend', suspended: next });
      return { state: next ? 'suspended' : 'resumed' };
    }

    const { id } = command;
    const source = db.prepare('SELECT * FROM source WHERE id = ?').get(id) as Source | undefined;
    if ('publicDraft' in command) {
      const snapshot = command.publicDraft;
      const revisions = command.dependencies;
      if (snapshot.event.id !== id) refuse();
      const draft = JSON.stringify(snapshot);
      if (command.kind === 'register') {
        if (source) refuse();
        db.prepare('INSERT INTO source VALUES (?, ?, ?, NULL, 1, NULL, ?, ?, ?, ?)')
          .run(id, snapshot.event.slug, actor, Number(command.cancelled === true), JSON.stringify(revisions), draft, command.privateRecord);
        return { generation: 1, state: 'draft' };
      }
      if (!source || source.registrar !== actor || source.slug !== snapshot.event.slug) refuse();
      const old = JSON.parse(source.revisions) as Dependencies;
      if (dependencyNames.some(name => revisions[name] < old[name]) ||
          dependencyNames.every(name => revisions[name] === old[name])) refuse();
      db.prepare(`UPDATE source SET verifier = NULL, verifier_generation = NULL, generation = generation + 1,
        cancelled = ?, revisions = ?, draft = ?, private_record = ? WHERE id = ?`).run(Number(command.cancelled === true), JSON.stringify(revisions), draft, command.privateRecord, id);
      const published = db.prepare("SELECT revision FROM candidate WHERE event_id = ? AND state = 'published'").get(id);
      if (published) invalidate(id, published.revision as number);
      return { generation: source.generation + 1, state: 'draft' };
    }

    if (!source) refuse();
    if ('generation' in command) {
      if (source.cancelled || command.generation !== source.generation || actor === source.registrar) refuse();
      if (command.kind === 'verify') {
        if (verified(source)) refuse();
        db.prepare('UPDATE source SET verifier = ?, verifier_generation = ? WHERE id = ?').run(actor, current.generation, id);
        return { state: 'verified' };
      }
      if (!verified(source)) refuse();
      const latest = db.prepare('SELECT revision, state FROM candidate WHERE event_id = ? ORDER BY revision DESC LIMIT 1').get(id);
      if (latest?.state === 'pending' || latest?.state === 'approved') {
        const prior = db.prepare('SELECT source_generation FROM candidate WHERE event_id = ? AND revision = ?').get(id, latest.revision!);
        if (prior?.source_generation === source.generation) refuse();
      }
      const active = db.prepare("SELECT snapshot, revision FROM candidate WHERE event_id = ? AND state = 'published'").get(id);
      const retired = db.prepare(`SELECT snapshot FROM candidate WHERE event_id = ? AND source_generation = ?
        AND state IN ('withdrawn', 'superseded')`).all(id, source.generation);
      const revision = Number(latest?.revision ?? 0) + 1;
      const snapshot = snapshotSchema.parse(JSON.parse(source.draft));
      if (command.publicCopy) {
        if (!active) refuse();
        const copy = command.publicCopy;
        const alreadyUsed = [active, ...retired].some(row => {
          const prior = snapshotSchema.parse(JSON.parse(row.snapshot as string)).event;
          return prior.title === copy.title && prior.description === copy.description;
        });
        if (alreadyUsed) refuse();
        snapshot.event.title = copy.title;
        snapshot.event.description = copy.description;
      } else if (active || retired.length) {
        refuse();
      }
      if (snapshot.event.asset && !command.mediaRights?.trim()) refuse();
      if (snapshot.event.asset) snapshot.event.asset.src = `/api/public/v1/assets/${id}/${revision}/${assetDigest}`;
      db.prepare("INSERT INTO candidate VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', NULL, NULL, ?)")
        .run(id, revision, source.generation, source.revisions, JSON.stringify(snapshot), hash(snapshot), actor, active?.revision ?? null);
      return { revision, state: 'pending', snapshotDigest: hash(snapshot), dependencies: JSON.parse(source.revisions), mediaRights: snapshot.event.asset ? command.mediaRights : null };
    }

    if (!('revision' in command)) refuse();
    const { revision } = command;
    const candidate = db.prepare('SELECT * FROM candidate WHERE event_id = ? AND revision = ?').get(id, revision) as Candidate | undefined;
    if (!candidate) refuse();
    if (command.kind === 'withdraw') {
      if (candidate.state === 'published') {
        invalidate(id, revision);
      } else {
        if (candidate.state !== 'pending' && candidate.state !== 'approved') refuse();
        db.prepare("UPDATE candidate SET state = 'withdrawn' WHERE event_id = ? AND revision = ?").run(id, revision);
      }
      return { state: 'withdrawn' };
    }

    if (source.cancelled || !verified(source) ||
        [source.registrar, source.verifier, candidate.preparer].includes(actor) ||
        db.prepare("SELECT 1 FROM evidence WHERE target = ? AND actor = ? AND kind = 'verify'").get(id, actor) ||
        candidate.source_generation !== source.generation || candidate.revisions !== source.revisions) refuse();
    const snapshot = snapshotSchema.parse(JSON.parse(candidate.snapshot));
    if (hash(snapshot) !== candidate.digest) refuse();

    if (command.kind === 'approve' || command.kind === 'reject') {
      if (candidate.state !== 'pending') refuse();
      const state = command.kind === 'approve' ? 'approved' : 'rejected';
      db.prepare('UPDATE candidate SET state = ?, approver = ?, authority_generation = ? WHERE event_id = ? AND revision = ?')
        .run(state, actor, current.generation, id, revision);
      return { state, snapshotDigest: candidate.digest, authorityGeneration: current.generation };
    }

    const authorizer = candidate.approver ? staff(candidate.approver) : undefined;
    const latest = db.prepare('SELECT MAX(revision) AS revision FROM candidate WHERE event_id = ?').get(id);
    const active = db.prepare("SELECT revision FROM candidate WHERE event_id = ? AND state = 'published'").get(id);
    if ((active?.revision ?? null) !== candidate.replaces || command.kind !== 'release' || candidate.state !== 'approved' || suspended() ||
        !authorizer?.active || authorizer.role !== 'publisher' || authorizer.generation !== candidate.authority_generation ||
        latest?.revision !== revision) refuse();
    db.prepare("UPDATE candidate SET state = 'superseded' WHERE event_id = ? AND state = 'published'").run(id);
    db.prepare("UPDATE candidate SET state = 'published' WHERE event_id = ? AND revision = ?").run(id, revision);
    append({ kind: 'release', revision, snapshot });
    return { state: 'published', snapshotDigest: candidate.digest };
  }

  return {
    setSyntheticStaff,
    command(actor: string, request: string, reason: string, input: Command) {
      const command = commandSchema.parse(input);
      return transaction(db, () => {
        const current = staff(actor);
        if (!current?.active || current.role !== roles[command.kind] || !request || request.length > 128 ||
            !reason.trim() || reason.length > 500) refuse();
        const digest = hash({ command, reason });
        const prior = db.prepare('SELECT * FROM evidence WHERE request = ?').get(request);
        if (prior) {
          if (prior.actor !== actor || prior.command_digest !== digest) refuse();
          return JSON.parse(prior.result as string);
        }
        const result = execute(actor, current, command);
        db.prepare('INSERT INTO evidence VALUES (?, ?, ?, ?, ?, ?, ?, ?)').run(request, actor, digest, command.kind, 'id' in command ? command.id : null, reason, JSON.stringify(result), Date.now());
        return result;
      });
    },
    export(after: number, key: Buffer, now = Date.now()) {
      return transaction(db, () => {
        const current = head();
        const sequence = current?.sequence ?? 0;
        if (!Number.isSafeInteger(after) || after < 0 || after > sequence) refuse();
        const entries = db.prepare('SELECT entry FROM outbox WHERE sequence > ? ORDER BY sequence LIMIT 50')
          .all(after).map(row => JSON.parse(row.entry as string));
        return seal({ watermark: {
          version: 1, stream: 'synthetic-events', sequence, digest: current?.digest ?? genesis,
          issuedAt: now, suspended: suspended(),
        }, entries }, key);
      }, false);
    },
    staffIdentity(actor: string) {
      return staff(actor);
    },
    dashboard() {
      return transaction(db, () => ({
        suspended: suspended(),
        sequence: head()?.sequence ?? 0,
        sources: db.prepare('SELECT id, draft, generation, revisions, cancelled, verifier, verifier_generation, registrar FROM source')
          .all().map(row => {
            const source = row as Source;
            return { id: source.id, generation: source.generation, ready: Boolean(!source.cancelled && verified(source)),
              snapshot: snapshotSchema.parse(JSON.parse(source.draft)), dependencies: JSON.parse(source.revisions) };
          }),
        candidates: db.prepare(`SELECT event_id, revision, source_generation, state, snapshot, digest, replaces, revisions
          FROM candidate ORDER BY event_id, revision DESC`).all(),
        history: db.prepare(`SELECT actor, kind, target, reason, result, recorded_at FROM evidence
          ORDER BY rowid DESC LIMIT 100`).all(),
      }), false);
    },
    sequenceDigest(sequence: number) {
      if (sequence === 0) return genesis;
      return db.prepare('SELECT digest FROM outbox WHERE sequence = ?').get(sequence)?.digest ?? null;
    },
    close: () => db.close(),
  };
}
