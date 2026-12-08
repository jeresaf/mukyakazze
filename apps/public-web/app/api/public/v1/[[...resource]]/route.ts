import { NextResponse, type NextRequest } from 'next/server';
import {
  categoriesResponseSchema, errorSchema, eventResponseSchema, filtersSchema, slugSchema, version,
} from '../../../../../lib/contract';
import { operationalSummarySchema, summarySchema } from '../../../../../magazine/contract';
import { magazineEdition, MagazineUnavailable } from '../../../../../magazine/reader';
import { FixtureUnavailable, InvalidFilters, openReader } from '../../../../../lib/reader';

type Code = 'invalid_filters' | 'not_found' | 'method_not_allowed' | 'unavailable';

type Context = { params: Promise<{ resource?: string[] }> };

async function read(request: NextRequest, { params }: Context) {
  const headers = new Headers({ 'Cache-Control': 'no-store' });
  const send = (status: number, payload: unknown) => {
    if (request.method === 'HEAD') {
      headers.set('Content-Type', 'application/json; charset=utf-8');
      return new Response(null, { status, headers });
    }
    return NextResponse.json(payload, { status, headers });
  };
  const fail = (status: number, error: Code) => send(status, errorSchema.parse({ version, error }));

  try {
    const { resource: route = [] } = await params;
    const search = request.nextUrl.searchParams;
    if (route[0] === 'editions') {
      if (search.size) return fail(400, 'invalid_filters');
      const edition = magazineEdition();
      if (route.length === 1) {
        if (!edition) return send(200, { version, editions: [] });
        const { language: _language, download: _download, events: _events, ...summary } = edition.detail;
        const schema = process.env.PUBLIC_WEB_MODE === 'operational-projection' ? operationalSummarySchema : summarySchema;
        return send(200, { version, editions: [schema.parse(summary)] });
      }
      if (!edition || route[1] !== edition.detail.slug) return fail(404, 'not_found');
      if (route.length === 2) return send(200, { version, edition: edition.detail });
      if (route.length === 3 && route[2] === 'reading') return send(200, { version, reading: edition.reading });
      return fail(404, 'not_found');
    }
    const reader = await openReader();
    const raw = Object.fromEntries(search);
    if (search.size !== Object.keys(raw).length) throw new InvalidFilters();
    if (route.length === 1 && route[0] === 'events') {
      const filters = filtersSchema.safeParse(raw);
      if (!filters.success) throw new InvalidFilters();
      return send(200, await reader.list(filters.data));
    }
    if (search.size) throw new InvalidFilters();
    if (route.length === 4 && route[0] === 'assets') {
      if (process.env.PUBLIC_WEB_MODE === 'operational-projection') {
        headers.set('Accept-Ranges', 'none');
        if (request.headers.has('range')) return new Response(null, { status: 416, headers });
      }
      const asset = await reader.asset(`/api/public/v1/${route.join('/')}`);
      if (!asset) return fail(404, 'not_found');
      headers.set('Content-Type', 'image/png');
      headers.set('Content-Length', String(asset.length));
      headers.set('X-Content-Type-Options', 'nosniff');
      return new Response(request.method === 'HEAD' ? null : asset, { headers });
    }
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
    if (!(error instanceof FixtureUnavailable || error instanceof MagazineUnavailable)) console.error('Public prototype reader failed');
    headers.set('Retry-After', '60');
    return fail(503, 'unavailable');
  }
}

function methodNotAllowed() {
  return NextResponse.json(errorSchema.parse({ version, error: 'method_not_allowed' }), {
    status: 405,
    headers: { Allow: 'GET, HEAD', 'Cache-Control': 'no-store' },
  });
}

export {
  read as GET, read as HEAD,
  methodNotAllowed as POST, methodNotAllowed as PUT, methodNotAllowed as PATCH,
  methodNotAllowed as DELETE, methodNotAllowed as OPTIONS,
};
