import { createStreamIngestion } from '../connector/ingestion.ts';
import { initializeSequence, readWithLease } from '../connector/projection-store.ts';
import type { database } from '../connector/storage.ts';
import { codec, editionSchema, stream, type Operation } from './contract.ts';

type Store = ReturnType<typeof database>;
function initialize(db: Store) {
  initializeSequence(db);
  db.exec(`
    CREATE TABLE IF NOT EXISTS edition (singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
      ordinal INTEGER NOT NULL, revision TEXT NOT NULL, snapshot TEXT);
    CREATE TABLE IF NOT EXISTS edition_history (revision TEXT PRIMARY KEY, ordinal INTEGER UNIQUE NOT NULL);
  `);
}
function current(db: Store) {
  const row = db.prepare('SELECT snapshot FROM edition WHERE snapshot IS NOT NULL').get();
  return row ? editionSchema.parse(JSON.parse(row.snapshot as string)) : null;
}
function apply(db: Store, op: Operation, suspended: number) {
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
