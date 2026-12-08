import { createServer } from 'node:http';
import { randomUUID } from 'node:crypto';
import { existsSync, readFileSync, statSync } from 'node:fs';
import { performance } from 'node:perf_hooks';
import { setTimeout as delay } from 'node:timers/promises';
import { z } from 'zod';
import { createAuthority } from '../connector/authority.ts';
import { createIngestion } from '../connector/ingestion.ts';
import { authenticate, leaseMs } from '../connector/protocol.ts';
import { database } from '../connector/storage.ts';
import { readState, trustedHead } from '../connector/projection-store.ts';
import { createMagazineAuthority } from '../magazine/authority.ts';
import { createMagazineIngestion } from '../magazine/projection.ts';
import { codec } from '../magazine/contract.ts';
import { atomic, equal, ingestPort, jsonFile, loopback, mac, magazinePaths, paths, readBody, respond } from './common.ts';

const entry = z.strictObject({ body: z.string(), mac: z.string() });
const request = z.discriminatedUnion('kind', [
  z.strictObject({ kind: z.literal('status'), nonce: z.uuid() }),
  z.strictObject({ kind: z.literal('batch'), nonce: z.uuid(), message: entry, reconcile: z.boolean() }),
]);
const ack = z.strictObject({
  nonce: z.uuid(), sequence: z.number().int().nonnegative(), digest: z.string().regex(/^[a-f0-9]{64}$/),
  quarantine: z.boolean(), target: z.number().int().nonnegative(),
});
const endpoint = `http://${loopback}:${ingestPort}/sync`;

export function syncClock(wallTime = Date.now, monotonicTime = () => performance.now()) {
  let wall = wallTime();
  let monotonic = monotonicTime();
  let resumeAt = monotonic;
  return () => {
    const now = wallTime();
    const elapsed = monotonicTime();
    const correction = now - wall - (elapsed - monotonic);
    if (Math.abs(correction) > 2000) {
      wall = now;
      monotonic = elapsed;
      // Forward corrections only shorten wall deadlines. The projection
      // also has an immutable monotonic deadline for every signed issuance.
      if (correction < 0 || elapsed < resumeAt) resumeAt = elapsed + leaseMs;
    }
    if (elapsed < resumeAt) throw new Error('Clock uncertain');
    return now;
  };
}

export async function serveIngestion(root: string, signal: AbortSignal) {
  function receiver(state: ReturnType<typeof paths> | ReturnType<typeof magazinePaths>, magazine: boolean) {
    if (magazine && !existsSync(state.anchor) && (existsSync(state.projection) || existsSync(state.status))) {
      throw new Error('Magazine recovery evidence is missing');
    }
    const key = readFileSync(state.key);
    const ingest = (magazine ? createMagazineIngestion : createIngestion)(state.projection, state.anchor, key);
    const projection = database(state.projection, true);
    const anchor = database(state.anchor, true);
    return { key, ingest, projection, anchor };
  }
  const events = receiver(paths(root), false);
  let magazine: ReturnType<typeof receiver> | undefined;
  if (existsSync(magazinePaths(root).key)) {
    try { magazine = receiver(magazinePaths(root), true); }
    catch { console.log('Magazine ingestion unavailable'); }
  }
  const now = syncClock();
  const server = createServer(async (req, res) => {
    try {
      if (req.method !== 'POST' || (req.url !== '/sync' && req.url !== '/magazine-sync') || req.headers.host !== `${loopback}:${ingestPort}`) {
        return respond(res, 404, { error: 'unavailable' });
      }
      const receiver = req.url === '/magazine-sync' ? magazine : events;
      if (!receiver) return respond(res, 503, { error: 'unavailable' });
      const { key, ingest, projection, anchor } = receiver;
      const body = await readBody(req, 550_000);
      const signature = req.headers['x-publication-mac'];
      if (typeof signature !== 'string' || !equal(signature, mac(key, '08D request', body))) {
        return respond(res, 403, { error: 'denied' });
      }
      const command = request.parse(JSON.parse(body));
      if (command.kind === 'batch') ingest.ingest(command.message, now(), command.reconcile);
      const current = readState(projection);
      const response = JSON.stringify({ nonce: command.nonce, sequence: current.sequence, digest: current.digest,
        quarantine: Boolean(current.quarantine), target: trustedHead(anchor)?.sequence ?? 0 });
      return respond(res, 200, { body: response, signature: mac(key, '08D acknowledgement', response) });
    } catch {
      return respond(res, 503, { error: 'unavailable' });
    }
  });
  server.requestTimeout = 4000;
  try {
    await new Promise<void>((resolve, reject) => {
      server.once('error', reject);
      server.listen(ingestPort, loopback, resolve);
    });
    if (!signal.aborted) await new Promise<void>(resolve => signal.addEventListener('abort', () => resolve(), { once: true }));
  } finally {
    await new Promise<void>(resolve => server.close(() => resolve()));
    for (const receiver of [events, magazine]) {
      if (!receiver) continue;
      receiver.projection.close();
      receiver.anchor.close();
      receiver.ingest.close();
    }
  }
}

export async function dispatch(root: string, signal: AbortSignal) {
  if (!existsSync(magazinePaths(root).key)) return dispatchStream(root, signal, false);
  await Promise.all([
    dispatchStream(root, signal, false),
    dispatchStream(root, signal, true).catch(() => { console.log('Magazine dispatcher unavailable'); }),
  ]);
}

async function dispatchStream(root: string, signal: AbortSignal, magazine: boolean) {
  const state = magazine ? magazinePaths(root) : paths(root);
  const key = readFileSync(state.key);
  const identity = statSync(state.source);
  const staff = magazine ? createAuthority(paths(root).source) : null;
  const authority = magazine
    ? createMagazineAuthority(state.source, magazinePaths(root).derivatives, actor => staff?.staffIdentity(actor))
    : createAuthority(state.source);
  const authenticateBatch = magazine ? codec.authenticate : authenticate;
  const now = syncClock();
  let backoff = 250;
  let lastError: string | null = null;
  let stage = 'status';
  const saved = z.strictObject({ sequence: z.number().int().nonnegative(), digest: z.string() });
  let previous: z.infer<typeof saved> | null = null;
  try {
    try {
      const disk = jsonFile(state.status) as { ack?: unknown };
      previous = saved.nullable().parse(disk.ack);
    } catch (error) {
      if ((error as NodeJS.ErrnoException).code !== 'ENOENT') throw new Error('Dispatch checkpoint unavailable');
    }
    async function send(input: Omit<Extract<z.infer<typeof request>, { kind: 'batch' }>, 'nonce'> | { kind: 'status' }) {
      const nonce = randomUUID();
      const body = JSON.stringify({ ...input, nonce });
      const result = await fetch(magazine ? `${endpoint.slice(0, -4)}magazine-sync` : endpoint, { method: 'POST', body, headers: { 'x-publication-mac': mac(key, '08D request', body) },
        signal: AbortSignal.any([signal, AbortSignal.timeout(8000)]) });
      if (!result.ok) throw new Error('Transport unavailable');
      const payload = entry.extend({ signature: z.string() }).omit({ mac: true }).parse(await result.json());
      if (!equal(payload.signature, mac(key, '08D acknowledgement', payload.body))) throw new Error('Invalid acknowledgement');
      const current = ack.parse(JSON.parse(payload.body));
      if (current.nonce !== nonce || authority.sequenceDigest(current.sequence) !== current.digest) throw new Error('Unexpected acknowledgement');
      return current;
    }
    while (!signal.aborted) {
      try {
        stage = 'source';
        const file = statSync(state.source);
        if (file.ino !== identity.ino || file.dev !== identity.dev) throw new Error('Source changed');
        stage = 'status';
        const current = await send({ kind: 'status' });
        stage = 'clock';
        const issued = now();
        stage = 'source';
        const message = authority.export(current.sequence, key, issued);
        const batch = authenticateBatch(message.body, message.mac, key);
        if (batch.watermark.sequence < current.target ||
            (previous && (batch.watermark.sequence < previous.sequence ||
              authority.sequenceDigest(previous.sequence) !== previous.digest))) throw new Error('Source watermark regressed');
        const expected = batch.entries.at(-1)?.sequence ?? current.sequence;
        stage = 'apply';
        const received = await send({ kind: 'batch', message, reconcile: expected === batch.watermark.sequence });
        if (received.sequence !== expected || received.target !== batch.watermark.sequence ||
            (expected === batch.watermark.sequence && received.quarantine) || now() - issued >= leaseMs) {
          throw new Error('Destination not current');
        }
        if (!previous || received.sequence >= previous.sequence) previous = { sequence: received.sequence, digest: received.digest };
        atomic(state.status, { ack: previous, checkedAt: Date.now(), status: received.sequence === received.target ? 'current' : 'catching-up' });
        if (lastError) console.log(magazine ? 'Magazine transport recovered' : 'Publication transport recovered');
        lastError = null;
        backoff = 250;
        await delay(received.sequence < received.target ? 25 : 1500, undefined, { signal });
      } catch (error) {
        if (signal.aborted) break;
        const reason = error instanceof Error && error.message === 'Clock uncertain' ? 'clock' :
          error instanceof Error && error.name === 'TimeoutError' ? 'timeout' :
            error instanceof Error && 'code' in error && error.code === 'ERR_SQLITE_ERROR' ? 'storage' : stage;
        if (lastError !== reason) console.log(`${magazine ? 'Magazine' : 'Publication'} transport unavailable (${reason})`);
        lastError = reason;
        atomic(state.status, { ack: previous, checkedAt: Date.now(), status: 'unavailable', reason });
        await delay(backoff, undefined, { signal }).catch(() => {});
        backoff = Math.min(backoff * 2, 4000);
      }
    }
  } finally {
    authority.close();
    staff?.close();
  }
}
