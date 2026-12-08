import { z } from 'zod';
import { canonical, wireDigest } from '../operational/events.ts';
import { digest, sequence, watermarkSchema } from '../connector/protocol.ts';
import { equal, mac } from '../demo/common.ts';
import { createStreamIngestion } from '../connector/ingestion.ts';
import { initializeSequence, readWithLease } from '../connector/projection-store.ts';
import type { database } from '../connector/storage.ts';
import { codec, editionSchema, operationalEditionSchema, stream, type Operation, type Edition } from './contract.ts';

type Store = ReturnType<typeof database>;
function initialize(db: Store) {
  initializeSequence(db);
  db.exec(`
    CREATE TABLE IF NOT EXISTS edition (singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
      ordinal INTEGER NOT NULL, revision TEXT NOT NULL, snapshot TEXT);
    CREATE TABLE IF NOT EXISTS edition_history (revision TEXT PRIMARY KEY, ordinal INTEGER UNIQUE NOT NULL);
  `);
}
function current(db: Store, schema: z.ZodType<Edition> = editionSchema) {
  const row = db.prepare('SELECT snapshot FROM edition WHERE snapshot IS NOT NULL').get();
  return row ? schema.parse(JSON.parse(row.snapshot as string)) : null;
}
type OperationalOperation = Exclude<Operation, { kind: 'release' }> |
  { kind: 'release'; ordinal: number; edition: z.infer<typeof operationalEditionSchema> };

function apply(db: Store, op: Operation | OperationalOperation, suspended: number) {
  if (op.kind === 'suspend') return Number(op.suspended);
  const row = db.prepare('SELECT ordinal, revision, snapshot FROM edition').get();
  if (op.kind === 'release') {
    if (row && op.ordinal <= Number(row.ordinal)) throw new Error('Stale edition');
    db.prepare('INSERT INTO edition_history VALUES (?, ?)').run(op.edition.detail.revision, op.ordinal);
    db.prepare('INSERT OR REPLACE INTO edition VALUES (1, ?, ?, ?)').run(
      op.ordinal, op.edition.detail.revision, JSON.stringify(op.edition));
  } else {
    if (!row?.snapshot || row.ordinal !== op.ordinal || row.revision !== op.revision) throw new Error('Stale withdrawal');
    db.prepare('UPDATE edition SET snapshot = NULL').run();
  }
  return suspended;
}
export function createMagazineIngestion(path: string, anchor: string, key: Buffer) {
  return createStreamIngestion(path, anchor, key, { authenticate: codec.authenticate, initialize, validate: current, apply });
}
export function readMagazineProjection(path: string, anchor: string, now = Date.now()) {
  return readWithLease(path, anchor, now, stream, current);
}

export const operationalStream = 'operational-magazine';
const operationalEntries = z.strictObject({
  watermark: watermarkSchema,
  entries: z.array(z.strictObject({
    sequence: sequence.min(1), previous: digest,
    operation: z.discriminatedUnion('kind', [
      z.strictObject({ kind: z.literal('release'), ordinal: sequence.min(1), edition: operationalEditionSchema }),
      z.strictObject({ kind: z.literal('withdraw'), ordinal: sequence.min(1), revision: z.uuid() }),
      z.strictObject({ kind: z.literal('suspend'), suspended: z.boolean() }),
    ]),
  })).max(50),
});

export function ingestOperationalMagazine(path: string, anchor: string, key: Buffer, environment: string) {
  return createStreamIngestion<OperationalOperation>(path, anchor, key, {
    authenticate(body, signature, secret) {
      if (secret.length !== 32 || Buffer.byteLength(body) > 512_000 ||
          !digest.safeParse(signature).success || !equal(signature, mac(secret, '09C batch', body))) {
        throw new Error('Unauthenticated magazine batch');
      }
      const raw: unknown = JSON.parse(body);
      if (canonical(raw) !== body) throw new Error('Noncanonical magazine batch');
      const batch = operationalEntries.parse(raw);
      if (batch.watermark.stream !== operationalStream || batch.watermark.environment !== environment) {
        throw new Error('Magazine stream mismatch');
      }
      return batch;
    },
    entryDigest: wireDigest, initialize, validate: db => current(db, operationalEditionSchema), apply,
  });
}

export function readOperationalMagazine(path: string, anchor: string, environment: string, now = Date.now()) {
  return readWithLease(path, anchor, now, operationalStream, db => current(db, operationalEditionSchema),
    undefined, environment);
}
