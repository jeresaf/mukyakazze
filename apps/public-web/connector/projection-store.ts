import { z } from 'zod';
import { database, transaction } from './storage.ts';
import { genesis, leaseMs, snapshotSchema, watermarkSchema, type Snapshot } from './protocol.ts';

const stateSchema = z.strictObject({
  sequence: z.number().int().nonnegative(), digest: z.string(),
  suspended: z.number().int().min(0).max(1), quarantine: z.number().int().min(0).max(1),
});
export type State = z.infer<typeof stateSchema>;
export const readState = (db: ReturnType<typeof database>) => stateSchema.parse(
  db.prepare('SELECT sequence, digest, suspended, quarantine FROM projection_state').get());

export function initializeProjection(db: ReturnType<typeof database>) {
  db.exec(`
    CREATE TABLE IF NOT EXISTS projection_state (singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
      sequence INTEGER NOT NULL, digest TEXT NOT NULL, suspended INTEGER NOT NULL, quarantine INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS applied (sequence INTEGER PRIMARY KEY, digest TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, slug TEXT NOT NULL UNIQUE, revision INTEGER NOT NULL, snapshot TEXT);
  `);
  db.prepare('INSERT OR IGNORE INTO projection_state VALUES (1, 0, ?, 0, 1)').run(genesis);
}

export function initializeAnchor(db: ReturnType<typeof database>) {
  db.exec('CREATE TABLE IF NOT EXISTS trusted_head (singleton INTEGER PRIMARY KEY CHECK (singleton = 1), watermark TEXT NOT NULL)');
}

export function trustedHead(db: ReturnType<typeof database>) {
  const row = db.prepare('SELECT watermark FROM trusted_head').get();
  return row ? watermarkSchema.parse(JSON.parse(row.watermark as string)) : null;
}

export function readSnapshots(db: ReturnType<typeof database>): Snapshot[] {
  const rows = db.prepare('SELECT snapshot FROM events WHERE snapshot IS NOT NULL LIMIT 1001').all();
  if (rows.length > 1000) throw new Error('Projection limit exceeded');
  const snapshots = rows.map(row => snapshotSchema.parse(JSON.parse(row.snapshot as string)));
  const categories = new Map<string, string>();
  const ids = new Map<string, string>();
  for (const { category } of snapshots) {
    const data = JSON.stringify(category);
    if ((categories.has(category.slug) && categories.get(category.slug) !== data) ||
      (ids.has(category.id) && ids.get(category.id) !== category.slug)) throw new Error('Projection category conflict');
    categories.set(category.slug, data);
    ids.set(category.id, category.slug);
  }
  if (categories.size > 50) throw new Error('Projection limit exceeded');
  return snapshots;
}

export function readProjection(path: string, anchorPath: string, now: number) {
  const db = database(path, true);
  try {
    const anchor = database(anchorPath, true);
    try {
      // Hold both read snapshots so an ingestion write cannot mix generations.
      return transaction(db, () => {
        const state = readState(db);
        return transaction(anchor, () => {
          const head = trustedHead(anchor);
          if (!head || state.quarantine || state.suspended || head.suspended ||
              state.sequence !== head.sequence || state.digest !== head.digest ||
              head.issuedAt > now || now - head.issuedAt >= leaseMs) throw new Error('Projection unavailable');
          return readSnapshots(db);
        }, false);
      }, false);
    } finally {
      anchor.close();
    }
  } finally {
    db.close();
  }
}
