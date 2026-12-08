import { createHash, createHmac, timingSafeEqual } from 'node:crypto';
import { z } from 'zod';
import { categorySchema, detailSchema } from '../lib/contract.ts';

const digest = z.string().regex(/^[a-f0-9]{64}$/);
const sequence = z.number().int().nonnegative().max(Number.MAX_SAFE_INTEGER);
const revision = sequence.min(1);
const id = detailSchema.shape.id;
export const genesis = '0'.repeat(64);
export const leaseMs = 30_000;
export const withdrawalObjectiveMs = 60_000;

// The only synthetic derivative is generated independently of admin and fixture storage.
export const syntheticPng = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4f4UBAASpAdQJZe+fAAAAAElFTkSuQmCC', 'base64');
export const assetDigest = createHash('sha256').update(syntheticPng).digest('hex');
export const snapshotSchema = z.strictObject({
  event: detailSchema,
  category: categorySchema,
}).refine(({ event, category }) => event.category.slug === category.slug &&
  event.category.label === category.label &&
  (event.asset === null || (event.asset.src.startsWith(`/api/public/v1/assets/${event.id}/`) && event.asset.src.endsWith(`/${assetDigest}`) &&
    event.asset.width === 1 && event.asset.height === 1)));

export const operationSchema = z.discriminatedUnion('kind', [
  z.strictObject({ kind: z.literal('release'), revision, snapshot: snapshotSchema }),
  z.strictObject({ kind: z.literal('withdraw'), id, revision }),
  z.strictObject({ kind: z.literal('suspend'), suspended: z.boolean() }),
]);
const entrySchema = z.strictObject({ sequence: revision, previous: digest, operation: operationSchema });
export const watermarkSchema = z.strictObject({
  version: z.literal(1), stream: z.literal('synthetic-events'), sequence,
  digest, issuedAt: sequence, suspended: z.boolean(),
});
const batchSchema = z.strictObject({
  watermark: watermarkSchema, entries: z.array(entrySchema).max(50),
});

export type Snapshot = z.infer<typeof snapshotSchema>;
export type Operation = z.infer<typeof operationSchema>;
export type Entry = z.infer<typeof entrySchema>;
export type Watermark = z.infer<typeof watermarkSchema>;
export type Batch = z.infer<typeof batchSchema>;

export function hash(value: unknown): string {
  return createHash('sha256').update(JSON.stringify(value)).digest('hex');
}

export function seal(batch: Batch, key: Buffer) {
  if (key.length < 32) throw new Error('Invalid connector key');
  const body = JSON.stringify(batchSchema.parse(batch));
  return { body, mac: createHmac('sha256', key).update(body).digest('hex') };
}

export function authenticate(body: string, mac: string, key: Buffer): Batch {
  if (Buffer.byteLength(body) > 512_000 || !digest.safeParse(mac).success || key.length < 32 ||
      !timingSafeEqual(Buffer.from(mac, 'hex'), createHmac('sha256', key).update(body).digest())) {
    throw new Error('Unauthenticated publication batch');
  }
  return batchSchema.parse(JSON.parse(body));
}
