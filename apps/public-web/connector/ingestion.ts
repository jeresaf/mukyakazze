import { database, transaction } from './storage.ts';
import { assetDigest, authenticate, hash, leaseMs, type Operation, type StreamBatch } from './protocol.ts';
import { initializeAnchor, initializeProjection, readSnapshots, readState, sampleLeaseClock, trustedHead, validateLeaseClock } from './projection-store.ts';
import { resolve } from 'node:path';

type Store = ReturnType<typeof database>;

export function createIngestion(path: string, anchorPath: string, key: Buffer, sampleClock = sampleLeaseClock) {
  return createStreamIngestion(path, anchorPath, key, {
    authenticate, initialize: initializeProjection, validate: readSnapshots, apply: applyEvent,
  }, sampleClock);
}

function applyEvent(db: Store, op: Operation, suspended: number) {
  if (op.kind === 'release') {
    const { event } = op.snapshot;
    if (event.asset && event.asset.src !== `/api/public/v1/assets/${event.id}/${op.revision}/${assetDigest}`) {
      throw new Error('Invalid derivative binding');
    }
    const previous = db.prepare('SELECT slug, revision FROM events WHERE id = ?').get(event.id);
    if (previous && (previous.slug !== event.slug || Number(previous.revision) >= op.revision)) {
      throw new Error('Stale publication revision');
    }
    db.prepare(`INSERT INTO events VALUES (?, ?, ?, ?) ON CONFLICT(id)
      DO UPDATE SET revision = excluded.revision, snapshot = excluded.snapshot`)
      .run(event.id, event.slug, op.revision, JSON.stringify(op.snapshot));
  } else if (op.kind === 'withdraw') {
    const removed = db.prepare('UPDATE events SET snapshot = NULL WHERE id = ? AND revision = ? AND snapshot IS NOT NULL')
      .run(op.id, op.revision);
    if (!removed.changes) throw new Error('Invalid withdrawal');
  } else {
    suspended = Number(op.suspended);
  }
  return suspended;
}

export function createStreamIngestion<T>(path: string, anchorPath: string, key: Buffer, adapter: {
  authenticate(body: string, mac: string, key: Buffer): StreamBatch<T>;
  initialize(db: Store): void;
  validate(db: Store): unknown;
  apply(db: Store, operation: T, suspended: number): number;
  entryDigest?: (entry: StreamBatch<T>['entries'][number]) => string;
}, sampleClock = sampleLeaseClock) {
  if (resolve(path) === resolve(anchorPath)) throw new Error('Projection and recovery anchor must be separate');
  const db = database(path);
  adapter.initialize(db);
  const anchor = database(anchorPath);
  initializeAnchor(anchor);

  return {
    ingest(message: { body: string; mac: string }, now = Date.now(), reconcile = false) {
      const clock = sampleClock();
      validateLeaseClock(now, clock);
      const { watermark, entries } = adapter.authenticate(message.body, message.mac, key);
      if (watermark.issuedAt > now || now - watermark.issuedAt >= leaseMs) throw new Error('Expired publication batch');

      // Commit the trusted head first. If the subsequent apply crashes, head
      // mismatch blocks readers until replay has caught the projection up.
      let failed = false;
      const result = transaction(db, () => {
        let { sequence, digest, suspended, quarantine } = readState(db);
        db.exec('SAVEPOINT apply_batch');
        try {
          transaction(anchor, () => {
            const prior = trustedHead(anchor);
            if (prior && (watermark.stream !== prior.stream ||
                ('environment' in watermark && (!('environment' in prior) || watermark.environment !== prior.environment)) ||
                watermark.sequence < prior.sequence || watermark.issuedAt < prior.issuedAt ||
                (watermark.sequence === prior.sequence && (watermark.digest !== prior.digest ||
                  watermark.suspended !== prior.suspended)))) throw new Error('Conflicting publication watermark');
            // Identically timed proof can never reset the lease.
            if (!prior || watermark.issuedAt > prior.issuedAt) {
              anchor.prepare('INSERT OR REPLACE INTO trusted_lease VALUES (1, ?, ?, ?)')
                .run(watermark.issuedAt, clock.bootId, clock.monotonic + leaseMs - (now - watermark.issuedAt));
            }
            if (!prior || watermark.sequence !== prior.sequence || watermark.issuedAt !== prior.issuedAt) {
              anchor.prepare('INSERT OR REPLACE INTO trusted_head VALUES (1, ?)').run(JSON.stringify(watermark));
            }
          });
          let last = entries[0]?.sequence ? entries[0].sequence - 1 : sequence;
          for (const entry of entries) {
            const entryDigest = (adapter.entryDigest ?? hash)(entry);
            if (entry.sequence !== last + 1 || entry.sequence > watermark.sequence) throw new Error('Unordered publication batch');
            last = entry.sequence;
            if (entry.sequence <= sequence) {
              if (db.prepare('SELECT digest FROM applied WHERE sequence = ?').get(entry.sequence)?.digest !== entryDigest) {
                throw new Error('Conflicting publication replay');
              }
              continue;
            }
            if (entry.sequence !== sequence + 1 || entry.previous !== digest) throw new Error('Publication sequence gap');
            suspended = adapter.apply(db, entry.operation, suspended);
            db.prepare('INSERT INTO applied VALUES (?, ?)').run(entry.sequence, entryDigest);
            sequence = entry.sequence;
            digest = entryDigest;
          }

          const caughtUp = sequence === watermark.sequence && digest === watermark.digest &&
            Boolean(suspended) === watermark.suspended;
          if (sequence > watermark.sequence || (sequence === watermark.sequence && !caughtUp) ||
              (sequence < watermark.sequence && entries.length < 50)) throw new Error('Publication sequence gap');
          if (reconcile && !caughtUp) throw new Error('Projection reconciliation incomplete');
          const original = readState(db);
          if (sequence !== original.sequence) adapter.validate(db);
          if (reconcile) quarantine = 0;
          if (sequence !== original.sequence || quarantine !== original.quarantine) {
            db.prepare('UPDATE projection_state SET sequence = ?, digest = ?, suspended = ?, quarantine = ?')
              .run(sequence, digest, suspended, quarantine);
          }
          db.exec('RELEASE apply_batch');
          return { sequence, caughtUp, quarantined: Boolean(quarantine) };
        } catch {
          db.exec('ROLLBACK TO apply_batch; RELEASE apply_batch; UPDATE projection_state SET quarantine = 1');
          failed = true;
          return null;
        }
      });
      if (failed) throw new Error('Publication batch could not be applied');
      return result!;
    },
    quarantine() {
      transaction(db, () => db.exec('UPDATE projection_state SET quarantine = 1'));
    },
    close() {
      try { db.close(); } finally { anchor.close(); }
    },
  };
}
