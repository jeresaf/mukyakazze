import { createHmac, timingSafeEqual } from 'node:crypto';
import { readFileSync, renameSync, writeFileSync } from 'node:fs';
import type { IncomingMessage, ServerResponse } from 'node:http';
import { join, isAbsolute } from 'node:path';

export const publicPort = 3081;
export const staffPort = 3082;
export const ingestPort = 3083;
export const loopback = '127.0.0.1';
export const roles = ['registrar', 'verifier', 'preparer', 'publisher', 'emergency'] as const;
export const actor = (role: string) => `synthetic-${role}`;

export function paths(root: string) {
  if (!isAbsolute(root)) throw new Error('Demo root must be absolute');
  return {
    source: join(root, 'private/source.sqlite'), key: join(root, 'private/transport-key'),
    credentials: join(root, 'private/credentials.json'), eventDate: join(root, 'private/event-date.json'), status: join(root, 'private/sync.json'),
    projection: join(root, 'reader/projection.sqlite'), anchor: join(root, 'reader/anchor.sqlite'),
  };
}

export function magazinePaths(root: string) {
  const base = paths(root);
  return {
    source: join(root, 'private/magazine-source.sqlite'), key: join(root, 'private/magazine-key'),
    status: join(root, 'private/magazine-sync.json'), projection: join(root, 'reader/magazine.sqlite'),
    anchor: join(root, 'reader/magazine-anchor.sqlite'), derivatives: join(root, 'reader/magazine-derivatives'),
    eventSource: base.source,
  };
}

export function atomic(path: string, data: unknown) {
  const pending = `${path}.${process.pid}.tmp`;
  writeFileSync(pending, JSON.stringify(data), { mode: 0o600 });
  renameSync(pending, path);
}

export function jsonFile(path: string): unknown {
  return JSON.parse(readFileSync(path, 'utf8'));
}

export function equal(left: string, right: string) {
  const a = Buffer.from(left);
  const b = Buffer.from(right);
  return a.length === b.length && timingSafeEqual(a, b);
}

export function mac(key: Buffer, domain: string, payload: string) {
  return createHmac('sha256', key).update(domain + '\0' + payload).digest('hex');
}

export async function readBody(req: IncomingMessage, limit: number, strictUtf8 = false) {
  let length = 0;
  const chunks: Buffer[] = [];
  for await (const chunk of req) {
    length += chunk.length;
    if (length > limit) throw new Error('Request too large');
    chunks.push(chunk);
  }
  const bytes = Buffer.concat(chunks);
  return strictUtf8 ? new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(bytes) : bytes.toString('utf8');
}

export function respond(res: ServerResponse, status: number, body: unknown) {
  res.writeHead(status, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
  res.end(JSON.stringify(body));
}
