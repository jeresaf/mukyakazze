import { assetParts } from './contract.ts';
import { verifiedBytes } from './derivatives.ts';
import { magazineEdition, MagazineUnavailable } from './reader.ts';

const chunkSize = 65536;
const transferTimeout = 60_000;
const clients = new Map<string, { active: number; starts: number[] }>();
let active = 0;

function reserve(peer: string, now: number) {
  // The synthetic route uses one trusted loopback peer. Input headers never identify a client.
  let client = clients.get(peer);
  if (!client) {
    // Keep the limiter bounded even if a future trusted peer adapter is added.
    for (const [key, record] of clients) {
      if (!record.active && record.starts.every(start => now - start >= 60_000)) clients.delete(key);
    }
    if (clients.size >= 128) return null;
    client = { active: 0, starts: [] };
    clients.set(peer, client);
  }
  client.starts = client.starts.filter(start => now - start < 60_000);
  if (client.active >= 2 || active >= 4 || client.starts.length >= 60) return null;
  client.starts.push(now);
  client.active++;
  active++;
  let finished = false;
  return () => {
    if (finished) return;
    finished = true;
    client.active--;
    active--;
  };
}

export function deliverEditionAsset(request: Request, parts: string[], peer = 'loopback') {
  const headers = new Headers({
    'Cache-Control': 'no-store, no-transform', 'X-Content-Type-Options': 'nosniff', 'Accept-Ranges': 'none',
  });
  const fail = (status: number) => {
    if (status === 429 || status === 503) headers.set('Retry-After', '5');
    return new Response(null, { status, headers });
  };
  if (request.headers.has('range')) return fail(416);
  const parsed = assetParts.safeParse(parts);
  if (!parsed.success) return fail(404);
  const [id, revision, assetId] = parsed.data;
  const release = reserve(peer, Date.now());
  if (!release) return fail(429);

  try {
    const edition = magazineEdition()?.detail;
    const asset = edition?.id === id && edition.revision === revision ?
      [edition.cover, edition.download].find(item => item?.id === assetId) : null;
    if (!edition || !asset) { release(); return fail(404); }
    let bytes: Uint8Array<ArrayBuffer> | undefined = verifiedBytes(
      (process.env.PUBLIC_WEB_MODE === 'operational-projection'
        ? process.env.PUBLIC_WEB_OPER_MAGAZINE_DERIVATIVES : process.env.PUBLIC_WEB_MAGAZINE_DERIVATIVES) ?? '', edition, asset);
    const confirmed = magazineEdition()?.detail;
    if (confirmed?.id !== id || confirmed.revision !== revision ||
        ![confirmed.cover, confirmed.download].some(item => item?.id === assetId && item.sha256 === asset.sha256) ||
        request.signal.aborted) {
      release();
      return fail(404);
    }
    headers.set('Content-Length', String(asset.bytes));
    headers.set('Content-Type', asset.type);
    if (asset.type === 'application/pdf') headers.set('Content-Disposition', 'attachment; filename="mukyakazze-synthetic-weekly.pdf"');
    if (request.method === 'HEAD') { release(); return new Response(null, { headers }); }
    let offset = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let stop: (() => void) | undefined;
    const finish = () => {
      if (stop) request.signal.removeEventListener('abort', stop);
      clearTimeout(timer);
      bytes = undefined;
      release();
    };
    const body = new ReadableStream<Uint8Array<ArrayBuffer>>({
      start(controller) {
        stop = () => {
          if (!bytes) return;
          controller.error(new Error('Delivery interrupted'));
          finish();
        };
        request.signal.addEventListener('abort', stop, { once: true });
        timer = setTimeout(stop, transferTimeout);
        if (request.signal.aborted) stop();
      },
      pull(controller) {
        if (!bytes) return;
        if (offset === bytes.length) { controller.close(); finish(); return; }
        controller.enqueue(bytes.slice(offset, offset += Math.min(chunkSize, bytes.length - offset)));
      },
      cancel: finish,
    }, { highWaterMark: 0 });
    return new Response(body, { headers });
  } catch (error) {
    release();
    return fail(error instanceof MagazineUnavailable ? 503 : 404);
  }
}
