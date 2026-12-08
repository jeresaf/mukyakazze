import { createHash, createHmac, timingSafeEqual } from 'node:crypto';
import { z } from 'zod';
import { categorySchema, detailSchema } from '../lib/contract.ts';

export const digest = z.string().regex(/^[a-f0-9]{64}$/);
export const sequence = z.number().int().nonnegative().max(Number.MAX_SAFE_INTEGER);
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
  event.category.label === category.label && event.price.kind !== 'from' &&
  (event.asset === null || (event.asset.src.startsWith(`/api/public/v1/assets/${event.id}/`) && event.asset.src.endsWith(`/${assetDigest}`) &&
    event.asset.width === 1 && event.asset.height === 1)));

export const operationSchema = z.discriminatedUnion('kind', [
  z.strictObject({ kind: z.literal('release'), revision, snapshot: snapshotSchema }),
  z.strictObject({ kind: z.literal('withdraw'), id, revision }),
  z.strictObject({ kind: z.literal('suspend'), suspended: z.boolean() }),
]);
const watermarkFields = { sequence, digest, issuedAt: sequence, suspended: z.boolean() };
export const environmentSchema = z.string().regex(/^phase09b-[a-z0-9-]{1,48}$/);
export const magazineEnvironmentSchema = z.string().regex(/^phase09c-[a-z0-9-]{1,48}$/);
export const watermarkSchema = z.union([
  z.strictObject({ version: z.literal(1), stream: z.enum(['synthetic-events', 'synthetic-magazine']), ...watermarkFields }),
  z.strictObject({ version: z.literal(1), stream: z.literal('operational-events'), environment: environmentSchema, ...watermarkFields }),
  z.strictObject({ version: z.literal(1), stream: z.literal('operational-magazine'), environment: magazineEnvironmentSchema, ...watermarkFields }),
]);
export type Watermark = z.infer<typeof watermarkSchema>;
export type StreamBatch<T> = { watermark: Watermark; entries: { sequence: number; previous: string; operation: T }[] };

export function streamCodec<T>(stream: Watermark['stream'], operation: z.ZodType<T>) {
  const schema = z.strictObject({
    watermark: watermarkSchema.refine(value => value.stream === stream),
    entries: z.array(z.strictObject({ sequence: revision, previous: digest, operation: z.json() })).max(50),
  });
  function parse(input: unknown): StreamBatch<T> {
    const { watermark, entries } = schema.parse(input);
    return { watermark, entries: entries.map(entry => ({ ...entry, operation: operation.parse(entry.operation) })) };
  }
  return {
    seal(batch: StreamBatch<T>, key: Buffer) {
      if (key.length < 32) throw new Error('Invalid connector key');
      const body = JSON.stringify(parse(batch));
      return { body, mac: createHmac('sha256', key).update(body).digest('hex') };
    },
    authenticate(body: string, mac: string, key: Buffer): StreamBatch<T> {
      if (Buffer.byteLength(body) > 512_000 || !digest.safeParse(mac).success || key.length < 32 ||
          !timingSafeEqual(Buffer.from(mac, 'hex'), createHmac('sha256', key).update(body).digest())) {
        throw new Error('Unauthenticated publication batch');
      }
      return parse(JSON.parse(body));
    },
  };
}

export type Snapshot = z.infer<typeof snapshotSchema>;
export type Operation = z.infer<typeof operationSchema>;
export type Batch = StreamBatch<Operation>;
export type Entry = Batch['entries'][number];
export const { seal, authenticate } = streamCodec('synthetic-events', operationSchema);

export function hash(value: unknown): string {
  return createHash('sha256').update(JSON.stringify(value)).digest('hex');
}
