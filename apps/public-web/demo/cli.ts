import { spawn, type ChildProcess } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { closeSync, existsSync, mkdirSync, openSync, readFileSync, realpathSync, statSync, unlinkSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';
import { fileURLToPath } from 'node:url';
import { createConnection } from 'node:net';
import { database } from '../connector/storage.ts';
import { readState, trustedHead } from '../connector/projection-store.ts';
import { createMagazineAuthority } from '../magazine/authority.ts';
import { createAuthority } from '../connector/authority.ts';
import { actor, atomic, ingestPort, jsonFile, loopback, magazinePaths, paths, publicPort, roles, staffPort } from './common.ts';
import { serveStaff } from './staff.ts';
import { dispatch, serveIngestion } from './sync.ts';

const script = fileURLToPath(import.meta.url);
const app = resolve(dirname(script), '..');
const root = resolve(process.argv[3] ?? join(app, '../../.local/phase08d-demo'));
const state = paths(root);
const pidPath = join(root, 'supervisor.json');
const magazineMode = process.env.PUBLIC_WEB_MAGAZINE_DEMO === '1' || existsSync(magazinePaths(root).key);
const build = join(app, magazineMode ? '.next-phase08e/BUILD_ID' : '.next-phase08d/BUILD_ID');
const command = process.argv[2];
const base = `http://${loopback}`;
const signal = new AbortController();
for (const event of ['SIGINT', 'SIGTERM'] as const) process.on(event, () => signal.abort());

function processStart(pid: number) {
  const stat = readFileSync(`/proc/${pid}/stat`, 'utf8');
  return stat.slice(stat.lastIndexOf(')') + 2).split(' ')[19];
}

function owner() {
  try {
    const { pid, born } = jsonFile(pidPath) as { pid: number; born: string };
    const argv = readFileSync(`/proc/${pid}/cmdline`, 'utf8').split('\0');
    return Number.isSafeInteger(pid) && pid > 1 && processStart(pid) === born &&
      argv.includes(script) && argv.includes('supervise') && argv.includes(root) ? pid : null;
  } catch { return null; }
}

function mode(path: string, permissions: number) {
  if (realpathSync(path) !== path || statSync(path).uid !== process.getuid?.() ||
      (statSync(path).mode & 0o777) !== permissions) throw new Error('Unsafe demo directory');
}

function prepare() {
  process.umask(0o077);
  mkdirSync(root, { recursive: true, mode: 0o700 });
  mode(root, 0o700);
  for (const name of ['private', 'reader']) {
    mkdirSync(join(root, name), { mode: 0o700, recursive: true });
    mode(join(root, name), 0o700);
  }
  if ((existsSync(state.status) || existsSync(state.projection)) &&
      (!existsSync(state.key) || (!existsSync(state.anchor) && !existsSync(magazinePaths(root).key)))) {
    throw new Error('Source recovery evidence is missing');
  }
  if (!existsSync(state.key)) writeFileSync(state.key, randomBytes(32), { flag: 'wx', mode: 0o600 });
  if (!existsSync(state.credentials)) atomic(state.credentials,
    Object.fromEntries(roles.map(role => [actor(role), randomBytes(18).toString('base64url')])));
  if (!existsSync(state.eventDate)) atomic(state.eventDate,
    new Date(Date.now() + 3 * 86_400_000).toISOString().slice(0, 10));
  const fresh = !existsSync(state.source);
  if (fresh && (existsSync(state.anchor) || existsSync(state.status))) throw new Error('Source recovery required');
  const authority = createAuthority(state.source);
  try {
    if (fresh) for (const role of roles) authority.setSyntheticStaff(actor(role), role, true);
    const magazine = magazinePaths(root);
    if (process.env.PUBLIC_WEB_MAGAZINE_DEMO === '1' && !existsSync(magazine.key)) {
      if ([magazine.source, magazine.projection, magazine.anchor, magazine.status].some(existsSync)) {
        throw new Error('Source recovery evidence is missing');
      }
      mkdirSync(magazine.derivatives, { mode: 0o700, recursive: true });
      mode(magazine.derivatives, 0o700);
      createMagazineAuthority(magazine.source, magazine.derivatives, actor => authority.staffIdentity(actor)).close();
      writeFileSync(magazine.key, randomBytes(32), { flag: 'wx', mode: 0o600 });
    }
  } finally {
    authority.close();
  }
}

function connect(port: number) {
  return new Promise<boolean>(resolve => {
    const socket = createConnection({ host: loopback, port });
    socket.setTimeout(1000);
    socket.once('connect', () => { socket.destroy(); resolve(true); });
    socket.once('error', () => resolve(false));
    socket.once('timeout', () => { socket.destroy(); resolve(false); });
  });
}

async function probe(port: number, route: string) {
  try { return (await fetch(`${base}:${port}${route}`, { signal: AbortSignal.timeout(6000) })).ok; }
  catch { return false; }
}

async function anyReaderReady() {
  return await probe(publicPort, '/api/public/v1/categories') ||
    (magazineMode && await probe(publicPort, '/api/public/v1/editions'));
}

async function waitFor(check: () => Promise<boolean>, seconds = 120) {
  const end = Date.now() + seconds * 1000;
  while (Date.now() < end && !signal.signal.aborted) {
    if (await check()) return;
    await delay(250);
  }
  throw new Error('Demo did not become ready');
}

async function runSupervisor() {
  if (owner()) throw new Error('Demo already running');
  if (existsSync(pidPath)) unlinkSync(pidPath);
  const fd = openSync(pidPath, 'wx', 0o600);
  writeFileSync(fd, JSON.stringify({ pid: process.pid, born: processStart(process.pid) }));
  closeSync(fd);
  const children: ChildProcess[] = [];
  const env: NodeJS.ProcessEnv = { PATH: process.env.PATH, NODE_ENV: 'production', NEXT_TELEMETRY_DISABLED: '1' };
  let childFailed = false;
  function launch(args: string[], extra = {}) {
    const child = spawn(process.execPath, args, { cwd: app, stdio: 'inherit', env: { ...env, ...extra } });
    children.push(child);
    child.on('exit', () => { if (!signal.signal.aborted) childFailed = true; signal.abort(); });
    child.on('error', () => { childFailed = true; signal.abort(); });
  }
  try {
    prepare();
    for (const port of [publicPort, staffPort, ingestPort]) if (await connect(port)) throw new Error('A demo port is occupied');
    launch(['--experimental-strip-types', script, 'ingest', root]);
    await waitFor(() => connect(ingestPort));
    launch(['--experimental-strip-types', script, 'staff', root]);
    await waitFor(() => probe(staffPort, '/health'));
    launch(['--experimental-strip-types', script, 'dispatch', root]);
    launch(['node_modules/next/dist/bin/next', 'start', '-H', loopback, '-p', String(publicPort)], {
      PUBLIC_WEB_DEMO_BUILD: magazineMode ? 'magazine' : '1', PUBLIC_WEB_MODE: 'synthetic-projection',
      PUBLIC_WEB_PROJECTION: state.projection, PUBLIC_WEB_ANCHOR: state.anchor,
      ...(existsSync(magazinePaths(root).key) ? {
        PUBLIC_WEB_MAGAZINE_PROJECTION: magazinePaths(root).projection,
        PUBLIC_WEB_MAGAZINE_ANCHOR: magazinePaths(root).anchor,
        PUBLIC_WEB_MAGAZINE_DERIVATIVES: magazinePaths(root).derivatives,
      } : {}),
    });
    await waitFor(anyReaderReady);
    console.log('Synthetic demo ready');
    if (!signal.signal.aborted) await new Promise<void>(resolve => signal.signal.addEventListener('abort', () => resolve(), { once: true }));
    if (childFailed) throw new Error('Demo component stopped');
  } finally {
    for (const child of children.reverse()) {
      if (child.exitCode !== null || child.signalCode !== null) continue;
      const stopped = new Promise(resolve => child.once('exit', resolve));
      child.kill('SIGTERM');
      let timer: NodeJS.Timeout | undefined;
      await Promise.race([stopped, new Promise(resolve => { timer = setTimeout(resolve, 4500); })]);
      clearTimeout(timer);
      if (child.exitCode === null && child.signalCode === null) child.kill('SIGKILL');
    }
    if (owner() === process.pid) unlinkSync(pidPath);
  }
}

async function main() {
  if (command === 'ingest') return serveIngestion(root, signal.signal);
  if (command === 'dispatch') return dispatch(root, signal.signal);
  if (command === 'staff') return serveStaff(root, signal.signal);
  if (command === 'supervise') return runSupervisor();
  if (command === 'start') {
    if (!existsSync(build)) throw new Error('Build the separate demo output first');
    if (owner()) throw new Error('Demo already running');
    prepare();
    const log = openSync(join(root, 'private/supervisor.log'), 'a', 0o600);
    const worker = spawn(process.execPath, ['--experimental-strip-types', script, 'supervise', root],
      { cwd: app, detached: true, stdio: ['ignore', log, log] });
    closeSync(log);
    worker.unref();
    try {
      await waitFor(async () => owner() === worker.pid && await probe(staffPort, '/health') &&
        await anyReaderReady());
    } catch (error) {
      if (owner() === worker.pid) worker.kill('SIGTERM');
      throw error;
    }
    console.log(`Public ${base}:${publicPort} · Staff ${base}:${staffPort}`);
    return;
  }
  if (command === 'stop') {
    const pid = owner();
    if (pid) { process.kill(pid, 'SIGTERM'); await waitFor(async () => owner() !== pid, 25); }
    console.log('Synthetic demo stopped');
    return;
  }
  if (command === 'credentials') {
    mode(join(root, 'private'), 0o700);
    for (const [name, password] of Object.entries(jsonFile(state.credentials) as Record<string, string>)) {
      console.log(`${name.replace('synthetic-', '')} ${password}`);
    }
    console.log(`Event date ${jsonFile(state.eventDate)}`);
    return;
  }
  if (command === 'diagnose') {
    let projection = null;
    let anchor = null;
    let sync = null;
    try {
      const db = database(state.projection, true);
      try { projection = readState(db); } finally { db.close(); }
      const evidence = database(state.anchor, true);
      try { anchor = trustedHead(evidence); } finally { evidence.close(); }
      sync = jsonFile(state.status);
    } catch {
      console.log('One or more demo stores unavailable');
    }
    console.log(JSON.stringify({ supervisor: Boolean(owner()), ingestion: await connect(ingestPort),
      projection, anchorSequence: anchor?.sequence ?? null,
      leaseAgeMs: anchor ? Date.now() - anchor.issuedAt : null, sync }));
    return;
  }
  if (command === 'status' || command === 'health') {
    const running = Boolean(owner());
    const staff = running && await probe(staffPort, '/health');
    const reader = running && await probe(publicPort, '/api/public/v1/categories');
    const magazine = magazineMode ? running && await probe(publicPort, '/api/public/v1/editions') : undefined;
    const existing = command === 'status' ? {
      fixture: await probe(3080, '/'), administrator: await probe(8081, '/health/ready/'),
    } : {};
    console.log(JSON.stringify({ running, staff, reader, magazine, ...existing }));
    if (command === 'health' && !(staff && reader && magazine !== false)) process.exitCode = 1;
    return;
  }
  throw new Error('Use start, status, health, diagnose, credentials or stop');
}

main().catch(error => {
  const publicMessage = /^(Build the separate|Demo |A demo port|Use start|Unsafe demo|Source recovery)/.test(error.message);
  console.error(publicMessage ? error.message : 'Synthetic demo operation unavailable');
  process.exitCode = 1;
});
