import type { NextApiRequest, NextApiResponse } from 'next';
import { Readable } from 'node:stream';
import { pipeline } from 'node:stream/promises';
import type { ReadableStream } from 'node:stream/web';
import { version } from '../../../../../lib/contract';
import { deliverEditionAsset } from '../../../../../magazine/delivery';

export const config = { api: { bodyParser: false, responseLimit: false } };

export default async function handler(req: NextApiRequest, res: NextApiResponse) {
  res.setHeader('Cache-Control', 'no-store, no-transform');
  if (req.method !== 'GET' && req.method !== 'HEAD') {
    res.setHeader('Allow', 'GET, HEAD');
    return res.status(405).json({ version, error: 'method_not_allowed' });
  }
  const url = new URL(req.url ?? '/', 'http://localhost');
  if (url.searchParams.size) {
    if (req.method === 'HEAD') return res.status(400).end();
    return res.status(400).json({ version, error: 'invalid_filters' });
  }

  const abort = new AbortController();
  const cancel = () => abort.abort();
  res.once('close', cancel);
  try {
    const headers = new Headers();
    if (req.headers.range !== undefined) headers.set('range', req.headers.range);
    const request = new Request(url, { method: req.method, headers, signal: abort.signal });
    const response = deliverEditionAsset(request, Array.isArray(req.query.asset) ? req.query.asset : []);
    res.statusCode = response.status;
    response.headers.forEach((value, name) => res.setHeader(name, value));
    if (!response.body) return res.end();
    const stream = Readable.fromWeb(response.body as ReadableStream<Uint8Array>, { highWaterMark: 65536 });
    await pipeline(stream, res, { signal: abort.signal });
  } catch (error) {
    if (!res.destroyed) throw error;
  } finally {
    res.off('close', cancel);
  }
}
