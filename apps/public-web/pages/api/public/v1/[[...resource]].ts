import type { NextApiRequest, NextApiResponse } from 'next';
import {
  categoriesResponseSchema, errorSchema, eventResponseSchema, filtersSchema, slugSchema, version,
} from '../../../../lib/contract';
import { FixtureUnavailable, InvalidFilters, openReader } from '../../../../lib/reader';

type Code = 'invalid_filters' | 'not_found' | 'method_not_allowed' | 'unavailable';

export default async function handler(req: NextApiRequest, res: NextApiResponse) {
  res.setHeader('Cache-Control', 'no-store');
  const send = (status: number, payload: unknown) => {
    if (req.method === 'HEAD') {
      res.status(status).setHeader('Content-Type', 'application/json; charset=utf-8');
      res.end();
    } else {
      res.status(status).json(payload);
    }
  };
  const fail = (status: number, error: Code) => send(status, errorSchema.parse({ version, error }));

  if (req.method !== 'GET' && req.method !== 'HEAD') {
    res.setHeader('Allow', 'GET, HEAD');
    return fail(405, 'method_not_allowed');
  }

  try {
    const reader = await openReader();
    const route = req.query.resource ?? [];
    const params = new URL(req.url ?? '/', 'http://127.0.0.1').searchParams;
    const raw = Object.fromEntries(params);
    if (params.size !== Object.keys(raw).length) throw new InvalidFilters();
    if (route.length === 1 && route[0] === 'events') {
      const filters = filtersSchema.safeParse(raw);
      if (!filters.success) throw new InvalidFilters();
      return send(200, await reader.list(filters.data));
    }
    if (params.size) throw new InvalidFilters();
    if (route.length === 1 && route[0] === 'categories') {
      return send(200, categoriesResponseSchema.parse({ version, categories: await reader.categories() }));
    }
    if (route.length === 2 && route[0] === 'events') {
      const slug = slugSchema.safeParse(route[1]);
      const event = slug.success ? await reader.event(slug.data) : null;
      if (event) return send(200, eventResponseSchema.parse({ version, event }));
    }
    return fail(404, 'not_found');
  } catch (error) {
    if (error instanceof InvalidFilters) return fail(400, 'invalid_filters');
    if (!(error instanceof FixtureUnavailable)) console.error('Public prototype reader failed');
    res.setHeader('Retry-After', '60');
    return fail(503, 'unavailable');
  }
}
