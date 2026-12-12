import { readFileSync } from 'node:fs';
import { z } from 'zod';
import { database, transaction } from './storage.ts';
import { genesis, leaseMs, snapshotSchema, watermarkSchema, type Snapshot, type Watermark } from './protocol.ts';

const stateSchema = z.strictObject({
  sequence: z.number().int().nonnegative(), digest: z.string(),
  suspended: z.number().int().min(0).max(1), quarantine: z.number().int().min(0).max(1),
});
export type State = z.infer<typeof stateSchema>;
export const readState = (db: ReturnType<typeof database>) => stateSchema.parse(
  db.prepare('SELECT sequence, digest, suspended, quarantine FROM projection_state').get());

export function initializeProjection(db: ReturnType<typeof database>) {
  initializeSequence(db);
  db.exec('CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, slug TEXT NOT NULL UNIQUE, revision INTEGER NOT NULL, snapshot TEXT)');
}

export function initializeSequence(db: ReturnType<typeof database>) {
  db.exec(`
    CREATE TABLE IF NOT EXISTS projection_state (singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
      sequence INTEGER NOT NULL, digest TEXT NOT NULL, suspended INTEGER NOT NULL, quarantine INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS applied (sequence INTEGER PRIMARY KEY, digest TEXT NOT NULL);
  `);
  db.prepare('INSERT OR IGNORE INTO projection_state VALUES (1, 0, ?, 0, 1)').run(genesis);
}

export function initializeAnchor(db: ReturnType<typeof database>) {
  db.exec(`
    CREATE TABLE IF NOT EXISTS trusted_head (singleton INTEGER PRIMARY KEY CHECK (singleton = 1), watermark TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS trusted_lease (singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
      issued_at INTEGER NOT NULL, boot_id TEXT NOT NULL, expires_monotonic INTEGER NOT NULL);
  `);
}

export interface LeaseClock {
  bootId: string;
  monotonic: number;
}

export function validateLeaseClock(now: number, clock: LeaseClock) {
  if (!Number.isSafeInteger(now) || now < 0 || !Number.isSafeInteger(clock.monotonic) ||
      clock.monotonic < 0 || clock.monotonic > Number.MAX_SAFE_INTEGER - leaseMs ||
      typeof clock.bootId !== 'string' || !clock.bootId.trim()) {
    throw new Error('Lease clock unavailable');
  }
}

export function sampleLeaseClock(): LeaseClock {
  // Linux gives both loopback processes a common monotonic clock and boot ID.
  const bootId = readFileSync('/proc/sys/kernel/random/boot_id', 'utf8').trim();
  if (!z.uuid().safeParse(bootId).success) throw new Error('Lease clock unavailable');
  return { bootId, monotonic: Number(process.hrtime.bigint() / 1_000_000n) };
}

export function trustedHead(db: ReturnType<typeof database>) {
  const row = db.prepare('SELECT watermark FROM trusted_head').get();
  return row ? watermarkSchema.parse(JSON.parse(row.watermark as string)) : null;
}

export function readSnapshots(db: ReturnType<typeof database>): Snapshot[];
export function readSnapshots<T extends { category: Snapshot['category'] }>(
  db: ReturnType<typeof database>, schema: z.ZodType<T>,
): T[];
export function readSnapshots<T extends { category: Snapshot['category'] }>(
  db: ReturnType<typeof database>, schema?: z.ZodType<T>,
) {
  const rows = db.prepare('SELECT snapshot FROM events WHERE snapshot IS NOT NULL LIMIT 1001').all();
  if (rows.length > 1000) throw new Error('Projection limit exceeded');
  const snapshots = rows.map(row => (schema ?? snapshotSchema).parse(JSON.parse(row.snapshot as string)));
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

export function readProjection(path: string, anchorPath: string, now: number, sampleClock = sampleLeaseClock) {
  return readWithLease(path, anchorPath, now, 'synthetic-events', db => readSnapshots(db), sampleClock);
}

export function readWithLease<T>(path: string, anchorPath: string, now: number,
  stream: Watermark['stream'],
  read: (db: ReturnType<typeof database>) => T, sampleClock = sampleLeaseClock, environment?: string) {
  const db = database(path, true);
  try {
    const anchor = database(anchorPath, true);
    try {
      // Hold both read snapshots so an ingestion write cannot mix generations.
      return transaction(db, () => {
        const state = readState(db);
        return transaction(anchor, () => {
          const head = trustedHead(anchor);
          const lease = anchor.prepare('SELECT issued_at, boot_id, expires_monotonic FROM trusted_lease').get();
          const clock = sampleClock();
          validateLeaseClock(now, clock);
          if (!head || head.stream !== stream ||
              ('environment' in head && head.environment !== environment) ||
              !lease || lease.issued_at !== head.issuedAt || lease.boot_id !== clock.bootId ||
              typeof lease.expires_monotonic !== 'number' || clock.monotonic >= lease.expires_monotonic ||
              state.quarantine || state.suspended || head.suspended ||
              state.sequence !== head.sequence || state.digest !== head.digest ||
              head.issuedAt > now || now - head.issuedAt >= leaseMs) throw new Error('Projection unavailable');
          return read(db);
        }, false);
      }, false);
    } finally {
      anchor.close();
    }
  } finally {
    db.close();
  }
}
