import { createHash, timingSafeEqual } from 'node:crypto';
import { closeSync, constants, fstatSync, openSync, readSync, realpathSync } from 'node:fs';
import { isAbsolute, join } from 'node:path';
import { z } from 'zod';
import { categorySchema, detailSchema } from '../lib/contract.ts';
import { createStreamIngestion } from '../connector/ingestion.ts';
import { initializeProjection, readSnapshots, readWithLease, type LeaseClock } from '../connector/projection-store.ts';
import { digest, environmentSchema, sequence, watermarkSchema } from '../connector/protocol.ts';
import { mac } from '../demo/common.ts';

export const stream = 'operational-events';
const imageLimit = 2 * 1024 * 1024;
export const snapshotSchema = z.strictObject({
  event: detailSchema, category: categorySchema,
  image: z.strictObject({ version: z.literal(1), sha256: digest, bytes: z.number().int().positive().max(imageLimit) }).nullable(),
}).refine(({ event, category, image }) =>
  event.category.slug === category.slug && event.category.label === category.label &&
  Boolean(event.asset) === Boolean(image));
const operation = z.discriminatedUnion('kind', [
  z.strictObject({ kind: z.literal('release'), revision: sequence.min(1), snapshot: snapshotSchema }),
  z.strictObject({ kind: z.literal('withdraw'), id: detailSchema.shape.id, revision: sequence.min(1) }),
]);
const batches = z.strictObject({
  watermark: watermarkSchema,
  entries: z.array(z.strictObject({ sequence: sequence.min(1), previous: digest, operation })).max(50),
});
export const labels = { batch: '09B batch', request: '09B request', ack: '09B acknowledgement' };

export function canonical(value: unknown): string {
  if (typeof value === 'string' && /[\uD800-\uDFFF]/u.test(value)) throw new Error('Unsupported Unicode');
  if (value === null || typeof value === 'boolean' || typeof value === 'string' ||
      (typeof value === 'number' && Number.isSafeInteger(value))) return JSON.stringify(value);
  if (Array.isArray(value)) return '[' + value.map(canonical).join(',') + ']';
  if (typeof value !== 'object' || value === null) throw new Error('Unsupported JSON');
  return '{' + Object.entries(value).sort(([a], [b]) => a < b ? -1 : a === b ? 0 : 1)
    .map(([key, item]) => {
      if (!/^[A-Za-z][A-Za-z0-9_]*$/.test(key)) throw new Error('Unsupported JSON key');
      return JSON.stringify(key) + ':' + canonical(item);
    }).join(',') + '}';
}
export const wireDigest = (value: unknown) => createHash('sha256').update(canonical(value)).digest('hex');

export function authenticate(body: string, signature: string, key: Buffer, environment: string) {
  if (key.length !== 32 || Buffer.byteLength(body) > 512_000 || !digest.safeParse(signature).success ||
      !timingSafeEqual(Buffer.from(signature, 'hex'), Buffer.from(mac(key, labels.batch, body), 'hex'))) {
    throw new Error('Unauthenticated operational batch');
  }
  const raw: unknown = JSON.parse(body);
  if (canonical(raw) !== body) throw new Error('Noncanonical operational batch');
  const batch = batches.parse(raw);
  if (batch.watermark.stream !== stream || batch.watermark.environment !== environment || batch.watermark.suspended) {
    throw new Error('Operational stream mismatch');
  }
  return batch;
}

export function ingestOperational(path: string, anchor: string, key: Buffer, environment: string, sampleClock?: () => LeaseClock) {
  return createStreamIngestion(path, anchor, key, {
    authenticate: (body, signature, secret) => authenticate(body, signature, secret, environment),
    entryDigest: wireDigest,
    initialize: initializeProjection,
    validate: db => readSnapshots<z.infer<typeof snapshotSchema>>(db, snapshotSchema),
    apply(db, op, suspended) {
      if (op.kind === 'release') {
        const { event, image } = op.snapshot;
        if (image && event.asset?.src !== `/api/public/v1/assets/${event.id}/${op.revision}/${image.sha256}`) {
          throw new Error('Unbound event image');
        }
        const prior = db.prepare('SELECT slug, revision FROM events WHERE id = ?').get(event.id);
        if (prior && (prior.slug !== event.slug || Number(prior.revision) >= op.revision)) throw new Error('Stale event revision');
        db.prepare(`INSERT INTO events VALUES (?, ?, ?, ?) ON CONFLICT(id)
          DO UPDATE SET revision=excluded.revision, snapshot=excluded.snapshot`)
          .run(event.id, event.slug, op.revision, JSON.stringify(op.snapshot));
      } else if (!db.prepare('UPDATE events SET snapshot = NULL WHERE id = ? AND revision = ? AND snapshot IS NOT NULL')
        .run(op.id, op.revision).changes) throw new Error('Stale event withdrawal');
      return suspended;
    },
  }, sampleClock);
}

export function readOperational(now: number) {
  const environment = environmentSchema.parse(process.env.PUBLIC_WEB_OPER_ENV);
  return readWithLease(process.env.PUBLIC_WEB_OPER_PROJECTION ?? '', process.env.PUBLIC_WEB_OPER_ANCHOR ?? '',
    now, stream, db => readSnapshots<z.infer<typeof snapshotSchema>>(db, snapshotSchema), undefined, environment);
}

export function operationalImage(path: string) {
  const entry = readOperational(Date.now()).find(row => row.event.asset?.src === path);
  const root = process.env.PUBLIC_WEB_OPER_IMAGES ?? '';
  if (!entry?.image || !entry.event.asset || !isAbsolute(root)) return null;
  const { bytes, sha256 } = entry.image;
  let data: Uint8Array<ArrayBuffer>;
  try {
    if (realpathSync(root) !== root) return null;
    const fd = openSync(join(root, sha256 + '.png'), constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK);
    try {
      const stat = fstatSync(fd);
      if (!stat.isFile() || stat.size !== bytes || bytes < 24) return null;
      data = new Uint8Array(bytes);
      let offset = 0;
      while (offset < bytes) {
        const count = readSync(fd, data, offset, bytes - offset, offset);
        if (!count) return null;
        offset += count;
      }
    } finally { closeSync(fd); }
  } catch { return null; }
  const header = Buffer.from(data.subarray(0, 24));
  if (header.subarray(0, 16).toString('hex') !== '89504e470d0a1a0a0000000d49484452' ||
      header.readUInt32BE(16) !== entry.event.asset.width || header.readUInt32BE(20) !== entry.event.asset.height ||
      createHash('sha256').update(data).digest('hex') !== sha256) return null;
  return readOperational(Date.now()).some(row => row.event.asset?.src === path && row.image?.sha256 === sha256) ? data : null;
}
