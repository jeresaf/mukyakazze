import { readFile } from 'node:fs/promises';
import { join } from 'node:path';
import { z } from 'zod';
import {
  categorySchema, detailSchema, listSchema, version,
  type Detail, type Filters, type PublicReader, type Summary,
} from './contract';
import { kampalaDate, offsetDate } from './dates';
import { readProjection } from '../connector/projection-store';
import { syntheticPng } from '../connector/protocol';
import { operationalImage, readOperational } from '../operational/events';

const storeSchema = z.strictObject({
  version: z.literal(version),
  categories: z.array(categorySchema).min(1).max(50),
  events: z.array(detailSchema).max(1000),
}).superRefine(({ categories, events }, context) => {
  const labels = new Map(categories.map(category => [category.slug, category.label]));
  const unique = (keys: string[]) => new Set(keys).size === keys.length;
  if (labels.size !== categories.length || !unique(categories.map(category => category.id)) ||
      !unique(events.map(event => event.id)) || !unique(events.map(event => event.slug)) ||
      events.some(event => labels.get(event.category.slug) !== event.category.label)) {
    context.addIssue({ code: 'custom', message: 'Invalid fixture relationships' });
  }
});

export class FixtureUnavailable extends Error {}
export class InvalidFilters extends Error {}

export async function openReader(now = Date.now()): Promise<PublicReader> {
  const mode = process.env.PUBLIC_WEB_MODE ?? (process.env.NODE_ENV === 'development' ? 'synthetic' : undefined);
  let store: z.infer<typeof storeSchema>;
  try {
    if (mode === 'synthetic') {
      const raw = await readFile(join(process.cwd(), 'fixtures/v1/public.json'), 'utf8');
      store = storeSchema.parse(JSON.parse(raw));
      if (store.events.some(event => event.asset && !event.asset.src.startsWith('/art/'))) throw new FixtureUnavailable();
    } else if (mode === 'synthetic-projection' || mode === 'operational-projection') {
      const snapshots = mode === 'operational-projection' ? readOperational(now) :
        readProjection(process.env.PUBLIC_WEB_PROJECTION ?? '', process.env.PUBLIC_WEB_ANCHOR ?? '', now);
      const categories = new Map(snapshots.map(row => [row.category.slug, row.category]));
      store = { version, categories: [...categories.values()], events: snapshots.map(row => row.event) };
    } else {
      throw new FixtureUnavailable();
    }
  } catch {
    throw new FixtureUnavailable();
  }

  const ordered = store.events.sort((a, b) =>
    Date.parse(a.startsAt) - Date.parse(b.startsAt) || a.id.localeCompare(b.id, 'en'));
  return {
    async asset(path) {
      if (mode === 'operational-projection') {
        try { return operationalImage(path); } catch { throw new FixtureUnavailable(); }
      }
      return mode === 'synthetic-projection' && ordered.some(event => event.asset?.src === path) ?
        Uint8Array.from(syntheticPng) : null;
    },
    async categories() { return store.categories; },
    async event(slug) { return ordered.find(event => event.slug === slug) ?? null; },
    async list({ q, category, from, to, page, limit }: Filters) {
      if (category && !store.categories.some(item => item.slug === category)) throw new InvalidFilters();
      const today = kampalaDate(now);
      const end = to ?? offsetDate(from ?? today, 31);
      const query = q?.toLocaleLowerCase('en-UG');
      const matches = ordered.filter(event => {
        const date = kampalaDate(event.startsAt);
        return (from ? date >= from : Date.parse(event.startsAt) >= now) && date < end &&
          (!category || event.category.slug === category) &&
          (!query || [event.title, event.description].some(value => value.toLocaleLowerCase('en-UG').includes(query)));
      });
      const pages = Math.max(1, Math.ceil(matches.length / limit));
      if (page > pages) throw new InvalidFilters();
      const start = (page - 1) * limit;
      return listSchema.parse({
        version, events: matches.slice(start, start + limit).map(summarize),
        pagination: { page, limit, total: matches.length, pages },
      });
    },
  };
}

function summarize(event: Detail): Summary {
  const { id, slug, title, startsAt, endsAt, category, venue, asset, price } = event;
  return { id, slug, title, startsAt, endsAt, category, venue, asset, price };
}
