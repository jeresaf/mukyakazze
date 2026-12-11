import { z } from 'zod';
import { digest, sequence, streamCodec } from '../connector/protocol.ts';
import { slugSchema } from '../lib/contract.ts';

export const stream = 'synthetic-magazine';
export const pdfLimit = 16 * 1024 * 1024;
export const coverLimit = 2 * 1024 * 1024;
const publicId = z.uuid();
const title = z.string().trim().min(1).max(160);
const text = z.string().trim().min(1).max(2500);
const descriptor = { id: publicId, sha256: digest };
const cover = z.strictObject({
  ...descriptor, type: z.literal('image/png'), bytes: z.number().int().positive().max(coverLimit),
  alt: title, width: z.literal(1), height: z.literal(1),
});
const pdf = z.strictObject({
  ...descriptor, type: z.literal('application/pdf'), bytes: z.number().int().positive().max(pdfLimit),
});
const fields = {
  version: z.literal(1), id: publicId, revision: publicId, slug: slugSchema,
  title, date: z.iso.date(), summary: z.string().trim().min(1).max(600), cover: cover.nullable(),
};
export const summarySchema = z.strictObject(fields);
export const detailSchema = z.strictObject({
  ...fields, language: z.literal('en'), download: pdf.nullable(), events: z.array(slugSchema).max(12),
});
const block = z.discriminatedUnion('kind', [
  z.strictObject({ kind: z.literal('paragraph'), text }),
  z.strictObject({ kind: z.literal('list'), items: z.array(text).min(1).max(12) }),
]);
export const readingSchema = z.strictObject({
  version: z.literal(1), id: publicId, revision: publicId, language: z.literal('en'),
  sections: z.array(z.strictObject({ heading: title, blocks: z.array(block).min(1).max(12) })).min(1).max(12),
});
const operationalCover = cover.extend({ width: z.literal(640), height: z.literal(800) });
export const operationalSummarySchema = summarySchema.extend({ cover: operationalCover });
const operationalDetail = detailSchema.extend({ cover: operationalCover, download: pdf.extend({ bytes: z.number().int().positive().max(256 * 1024) }).nullable() });
const matchingEdition = ({ detail, reading }: { detail: { id: string; revision: string }; reading: Reading }) =>
  detail.id === reading.id && detail.revision === reading.revision;
type Reading = z.infer<typeof readingSchema>;
export const editionSchema = z.strictObject({ detail: detailSchema, reading: readingSchema })
  .refine(edition => matchingEdition(edition) && (!edition.detail.cover || !edition.detail.download ||
    edition.detail.cover.id !== edition.detail.download.id));
export const operationalEditionSchema = z.strictObject({ detail: operationalDetail, reading: readingSchema })
  .refine(edition => matchingEdition(edition) && edition.detail.cover.id !== edition.detail.download?.id);
export const operations = z.discriminatedUnion('kind', [
  z.strictObject({ kind: z.literal('release'), ordinal: sequence.min(1), edition: editionSchema }),
  z.strictObject({ kind: z.literal('withdraw'), ordinal: sequence.min(1), revision: publicId }),
  z.strictObject({ kind: z.literal('suspend'), suspended: z.boolean() }),
]);
export const codec = streamCodec(stream, operations);
export type Edition = z.infer<typeof editionSchema> | z.infer<typeof operationalEditionSchema>;
export type EditionDetail = Edition['detail'];
export type Operation = z.infer<typeof operations>;
export type Derivative = NonNullable<EditionDetail['cover'] | EditionDetail['download']>;
export const assetRoute = (edition: EditionDetail, asset: Derivative) =>
  `/api/public/v1/edition-assets/${edition.id}/${edition.revision}/${asset.id}`;
export const assetKey = (edition: EditionDetail, asset: Derivative) =>
  `${edition.id}-${edition.revision}-${asset.id}`;
export const assetParts = z.tuple([publicId, publicId, publicId]);
