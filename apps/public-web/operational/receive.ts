import { createServer } from 'node:http';
import { existsSync, readFileSync, lstatSync, writeFileSync } from 'node:fs';
import { isAbsolute, dirname } from 'node:path';
import { z } from 'zod';
import { database } from '../connector/storage.ts';
import { readState, readWithLease, trustedHead } from '../connector/projection-store.ts';
import { environmentSchema, magazineEnvironmentSchema } from '../connector/protocol.ts';
import { equal, mac, readBody, respond } from '../demo/common.ts';
import { syncClock } from '../demo/sync-clock.ts';
import { canonical, ingestOperational, labels } from './events.ts';

import { ingestOperationalMagazine, operationalStream } from '../magazine/projection.ts';

const magazine = process.argv[2] === 'magazine';
const settings = magazine ? 'PUBLIC_WEB_OPER_MAGAZINE_' : 'PUBLIC_WEB_OPER_';
const stream = magazine ? operationalStream : 'operational-events';
const domain = magazine ? { request: '09C request', ack: '09C acknowledgement' } : labels;
const schema = magazine ? magazineEnvironmentSchema : environmentSchema;
const environment = schema.parse(process.env[settings + 'ENV']);
const projectionPath = process.env[settings + 'PROJECTION'] ?? '';
const anchorPath = process.env[settings + 'ANCHOR'] ?? '';
const keyPath = process.env[settings + 'KEY'] ?? '';
const initialized = anchorPath + '.initialized';
const port = magazine ? 3195 : 3193;
if (![projectionPath, anchorPath, keyPath].every(isAbsolute) || dirname(projectionPath) === dirname(anchorPath) ||
    (!existsSync(anchorPath) && (existsSync(projectionPath) || existsSync(initialized) ||
      process.env[settings + 'BOOTSTRAP'] !== '1'))) {
  throw new Error('Isolated paths and trusted recovery evidence are required');
}
const keyStat = lstatSync(keyPath);
if (!keyStat.isFile() || keyStat.mode & 0o077) throw new Error('Invalid operational key file');
const key = readFileSync(keyPath);
if (key.length !== 32) throw new Error('Invalid operational key length');
const createIngestion = magazine ? ingestOperationalMagazine : ingestOperational;
const ingest = createIngestion(projectionPath, anchorPath, key, environment);
const projection = database(projectionPath, true);
const anchor = database(anchorPath, true);
const existing = trustedHead(anchor);
if ((existing && (existing.stream !== stream || (!('environment' in existing) || existing.environment !== environment))) ||
    (existsSync(initialized) && (!existing || readFileSync(initialized, 'utf8') !== environment))) {
  throw new Error('Operational recovery environment mismatch');
}
const now = syncClock();
const commandSchema = z.discriminatedUnion('kind', [
  z.strictObject({ kind: z.literal('status'), environment: schema, nonce: z.uuid() }),
  z.strictObject({ kind: z.literal('observe'), environment: schema, nonce: z.uuid() }),
  z.strictObject({ kind: z.literal('batch'), environment: schema, nonce: z.uuid(),
    reconcile: z.boolean(), message: z.strictObject({ body: z.string(), mac: z.string() }) }),
]);
const server = createServer(async (req, res) => {
  try {
    if (req.method !== 'POST' || req.url !== '/sync' || req.headers.host !== `127.0.0.1:${port}`) {
      return respond(res, 404, { error: 'unavailable' });
    }
    const body = await readBody(req, 550_000, true);
    const signature = req.headers['x-publication-mac'];
    if (typeof signature !== 'string' || !equal(signature, mac(key, domain.request, body))) {
      return respond(res, 403, { error: 'denied' });
    }
    const raw: unknown = JSON.parse(body);
    if (magazine && canonical(raw) !== body) return respond(res, 403, { error: 'denied' });
    const command = commandSchema.parse(raw);
    if (command.environment !== environment) return respond(res, 403, { error: 'denied' });
    if (command.kind === 'batch') {
      ingest.ingest(command.message, now(), command.reconcile);
      if (!existsSync(initialized)) writeFileSync(initialized, environment, { flag: 'wx', mode: 0o600 });
    }
    const current = readState(projection);
    const head = trustedHead(anchor);
    let observed = {};
    if (command.kind === 'observe') {
      let fresh = false;
      try {
        fresh = readWithLease(projectionPath, anchorPath, Date.now(), stream, () => true, undefined, environment);
      } catch {
        // The current reader would deny access without a matching trusted lease.
      }
      observed = { fresh, suspended: Boolean(current.suspended), issuedAt: fresh ? head?.issuedAt ?? null : null };
    }
    const signed = canonical({ nonce: command.nonce, environment, sequence: current.sequence, digest: current.digest,
      quarantine: Boolean(current.quarantine), target: head?.sequence ?? 0, ...observed });
    return respond(res, 200, { body: signed, signature: mac(key, domain.ack, signed) });
  } catch {
    return respond(res, 503, { error: 'unavailable' });
  }
});
server.requestTimeout = 4000;
server.listen(port, '127.0.0.1');
process.on('SIGTERM', () => server.close(() => { projection.close(); anchor.close(); ingest.close(); }));
