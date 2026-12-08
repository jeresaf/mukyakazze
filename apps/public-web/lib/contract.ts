import { z } from 'zod';

export const version = 1 as const;
const id = z.string().regex(/^[a-z][a-z0-9-]{1,59}$/);
export const slugSchema = z.string().max(64).regex(/^[a-z0-9]+(?:-[a-z0-9]+)*$/);
const label = z.string().min(1).max(160);
const timestamp = z.iso.datetime({ offset: true });
export const categorySchema = z.strictObject({
  id, slug: slugSchema, label, description: z.string().min(1).max(240),
});
const categoryLink = z.strictObject({ slug: slugSchema, label });
export const venueSchema = z.strictObject({ name: label, locality: label });
export const organizerSchema = z.strictObject({ name: label });
export const assetSchema = z.strictObject({
  src: z.string().regex(/^\/(?:art\/[a-z-]+\.png|api\/public\/v1\/assets\/[a-z][a-z0-9-]{1,59}\/[1-9][0-9]{0,15}\/[a-f0-9]{64})$/),
  alt: z.string().min(1).max(180),
  width: z.number().int().min(1).max(2400),
  height: z.number().int().min(1).max(2400),
  type: z.literal('image/png'),
});
const price = z.discriminatedUnion('kind', [
  z.strictObject({ kind: z.literal('free'), amount: z.literal(0) }),
  z.strictObject({ kind: z.literal('priced'), amount: z.number().int().positive().max(100_000_000) }),
  z.strictObject({ kind: z.literal('from'), amount: z.number().int().positive().max(100_000_000) }),
  z.strictObject({ kind: z.literal('unknown'), amount: z.null() }),
]);
const summaryFields = {
  id, slug: slugSchema, title: label, startsAt: timestamp, endsAt: timestamp.nullable(),
  category: categoryLink, venue: venueSchema, asset: assetSchema.nullable(), price,
};
export const summarySchema = z.strictObject(summaryFields);
export const detailSchema = z.strictObject({
  ...summaryFields,
  description: z.string().min(1).max(2800),
  organizer: organizerSchema.nullable(),
  address: label.nullable(),
}).refine(event => event.endsAt === null || Date.parse(event.endsAt) > Date.parse(event.startsAt));

export const dateSchema = z.iso.date().refine(date => date >= '2000-01-01' && date <= '2100-01-01');
const positiveInteger = (max: number, fallback: number) =>
  z.string().regex(/^[1-9]\d{0,3}$/).transform(Number).pipe(z.number().max(max)).optional()
    .transform(value => value ?? fallback);
export const discoverySchema = z.strictObject({
  q: z.string().max(100).trim().optional(),
  category: slugSchema.optional(),
});
export const filtersSchema = discoverySchema.extend({
  from: dateSchema.optional(),
  to: dateSchema.optional(),
  page: positiveInteger(1000, 1),
  limit: positiveInteger(50, 6),
}).refine(({ from, to }) => {
  if (!to) return true;
  if (!from) return false;
  const days = (Date.parse(to) - Date.parse(from)) / 86_400_000;
  return days > 0 && days <= 31;
});

export const paginationSchema = z.strictObject({
  page: z.number().int().min(1).max(1000),
  limit: z.number().int().min(1).max(50),
  total: z.number().int().nonnegative(),
  pages: z.number().int().min(1).max(1000),
});
export const listSchema = z.strictObject({
  version: z.literal(version), events: z.array(summarySchema).max(50), pagination: paginationSchema,
});
export const eventResponseSchema = z.strictObject({ version: z.literal(version), event: detailSchema });
export const categoriesResponseSchema = z.strictObject({
  version: z.literal(version), categories: z.array(categorySchema).max(50),
});
export const errorSchema = z.strictObject({
  version: z.literal(version),
  error: z.enum(['invalid_filters', 'not_found', 'method_not_allowed', 'unavailable']),
});
export type Filters = z.output<typeof filtersSchema>;
export type Summary = z.infer<typeof summarySchema>;
export type Detail = z.infer<typeof detailSchema>;
export type Category = z.infer<typeof categorySchema>;
export type Page = z.infer<typeof listSchema>;

export interface PublicReader {
  asset(path: string): Promise<Uint8Array<ArrayBuffer> | null>;
  list(filters: Filters): Promise<Page>;
  event(slug: string): Promise<Detail | null>;
  categories(): Promise<Category[]>;
}
