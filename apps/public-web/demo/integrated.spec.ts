import { expect, test, type Browser, type Page } from '@playwright/test';
import { backup } from 'node:sqlite';
import { database } from '../connector/storage.ts';
import { execFileSync } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { chmodSync, mkdtempSync, readFileSync, renameSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createAuthority } from '../connector/authority.ts';
import { jsonFile, mac, paths } from './common.ts';
import { syncClock } from './sync-clock.ts';

const publicUrl = 'http://127.0.0.1:3081';
const staffOrigin = 'http://127.0.0.1:3082';
const staffUrl = staffOrigin + '/phase08d-staff';
const event = 'Synthetic Courtyard Session';
function assertDispatcher(pid: number | undefined): asserts pid is number {
  if (!pid) throw new Error('Expected a demo dispatcher process');
}
const privateMarker = 'SYNTHETIC_08D_PRIVATE_NOTE_AND_CONTACT';

async function login(browser: Browser, role: string, credentials: Record<string, string>) {
  const context = await browser.newContext();
  const page = await context.newPage();
  await page.goto(staffUrl);
  await page.getByLabel('Role').fill(role);
  await page.getByLabel('Password').fill(credentials[`synthetic-${role}`]);
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page.getByText(`Signed in as ${role}`)).toBeVisible();
  return page;
}

async function action(page: Page, label: string, revision?: number, options?: { title?: string; description?: string }) {
  const parent = revision ? page.locator('article').filter({ hasText: `revision ${revision}` }) : page.locator('section');
  const form = parent.locator('form').filter({ has: page.getByRole('button', { name: label, exact: true }) });
  await form.getByLabel('Reason').fill('Synthetic lifecycle qualification');
  if (label === 'Request publication') {
    await form.getByLabel('Media rights reference').fill('Synthetic media review');
    if (options?.title) await form.getByLabel('Replacement public title').fill(options.title);
    if (options?.description) await form.getByLabel('Replacement description').fill(options.description);
  }
  const [response] = await Promise.all([
    page.waitForResponse(response => response.url().endsWith('/command') && response.request().method() === 'POST'),
    form.getByRole('button', { name: label, exact: true }).click(),
  ]);
  expect(response.status()).toBe(303);
}

test('permits forward corrections and fences backward clock changes', () => {
  let wall = 10_000;
  let monotonic = 500;
  const now = syncClock(() => wall, () => monotonic);
  wall += 500;
  monotonic += 500;
  expect(now()).toBe(wall);
  wall += 3768;
  expect(now()).toBe(wall);
  wall -= 4000;
  expect(now).toThrow('Clock uncertain');
  wall += 29_000;
  monotonic += 29_000;
  expect(now).toThrow('Clock uncertain');
  wall += 1000;
  monotonic += 1000;
  expect(now()).toBe(wall);
});

test('qualifies private staff, integrated discovery, synchronization and recovery', async ({ browser, request }) => {
  const root = mkdtempSync(join(tmpdir(), 'phase08d-browser-'));
  const file = paths(root);
  const cli = (kind: string) => execFileSync(process.execPath,
    ['--experimental-strip-types', 'demo/cli.ts', kind, root], { timeout: 65_000, stdio: ['ignore', 'pipe', 'pipe'] });
  try {
    cli('start');
    const credentials = jsonFile(file.credentials) as Record<string, string>;
    const date = jsonFile(file.eventDate) as string;
    const dayAfter = new Date(Date.parse(date) + 86_400_000).toISOString().slice(0, 10);
    const range = `from=${date}&to=${dayAfter}`;
    const listing = `${publicUrl}/api/public/v1/events?${range}&q=courtyard`;
    const detail = `${publicUrl}/events/demo-evening`;
    const calendar = `${publicUrl}/calendar?month=${date.slice(0, 7)}`;
    const read = async (url: string) => {
      const response = await request.get(url);
      const body = await response.text();
      expect(body).not.toContain(privateMarker);
      return { response, body };
    };
    const categories = `${publicUrl}/api/public/v1/categories`;
    expect((await read(categories)).body).toContain('"categories":[]');
    const registrar = await login(browser, 'registrar', credentials);
    await action(registrar, 'Register synthetic event');
    await expect(registrar.getByRole('button', { name: 'Verify' })).toHaveCount(0);
    expect((await request.get(detail)).status()).toBe(404);
    const verifier = await login(browser, 'verifier', credentials);
    await action(verifier, 'Verify');
    const preparer = await login(browser, 'preparer', credentials);
    await action(preparer, 'Request publication');
    await expect(preparer.getByRole('heading', { name: 'Pending approval · revision 1' })).toBeVisible();
    const csrf = await preparer.locator('form[action$="/command"] input[name="csrf"]').first().getAttribute('value');
    expect((await preparer.request.post(`${staffUrl}/command`, {
      form: { kind: 'approve', csrf: csrf ?? '', number: '1', reason: 'Unauthorized', nonce: randomUUID() },
      headers: { origin: staffOrigin },
    })).status()).toBe(403);
    const publisher = await login(browser, 'publisher', credentials);
    await action(publisher, 'Approve', 1);
    await expect(publisher.getByRole('heading', { name: 'Approved · revision 1' })).toBeVisible();
    await action(publisher, 'Release', 1);
    await expect.poll(async () => (await request.get(detail)).status()).toBe(200);
    const anonymous = await browser.newPage({ viewport: { width: 390, height: 844 } });
    await anonymous.goto(publicUrl);
    await expect(anonymous.getByRole('link', { name: event }).first()).toBeVisible();
    await anonymous.goto(`${publicUrl}/events?${range}&category=demo-music&q=courtyard`);
    await expect(anonymous.getByRole('link', { name: event })).toBeVisible();
    await anonymous.goto(calendar);
    await expect(anonymous.getByRole('link', { name: event }).first()).toBeVisible();
    await anonymous.goto(detail);
    await expect(anonymous).toHaveTitle(new RegExp(event));
    expect((await read(listing)).body).toContain(event);
    expect((await request.get(`${listing}&page=2`)).status()).toBe(400);
    const eventResponse = await request.get(`${publicUrl}/api/public/v1/events/demo-evening`);
    const asset = `${publicUrl}${(await eventResponse.json()).event.asset.src}`;
    expect((await request.get(asset)).status()).toBe(200);

    const key = readFileSync(file.key);
    const authBase = 'http://127.0.0.1:3083/sync';
    expect((await request.post(authBase, { data: '{}' })).status()).toBe(403);
    const { pid: supervisor } = jsonFile(join(root, 'supervisor.json')) as { pid: number };
    const children = readFileSync(`/proc/${supervisor}/task/${supervisor}/children`, 'utf8').trim().split(/\s+/).map(Number);
    const dispatcher = children.find(pid => readFileSync(`/proc/${pid}/cmdline`, 'utf8').split('\0').includes('dispatch'));
    assertDispatcher(dispatcher);
    process.kill(dispatcher, 'SIGSTOP');
    const authority = createAuthority(file.source);
    try {
      // Retry the same already-applied batch without using its first ACK.
      const batch = authority.export(0, key);
      for (let attempt = 0; attempt < 2; attempt++) {
        const body = JSON.stringify({ kind: 'batch', nonce: randomUUID(), message: batch, reconcile: true });
        const response = await request.post(authBase, { data: body, headers: { 'x-publication-mac': mac(key, '08D request', body) } });
        expect(response.status()).toBe(200);
      }
    } finally {
      authority.close();
      process.kill(dispatcher, 'SIGCONT');
    }

    await preparer.reload();
    await action(preparer, 'Request publication', undefined, {
      title: 'Corrected Synthetic Courtyard Session', description: 'A reviewed replacement for the synthetic event.',
    });
    await publisher.reload();
    await action(publisher, 'Approve', 2);
    await action(publisher, 'Release', 2);
    await expect.poll(async () => (await read(detail)).body.includes('Corrected Synthetic Courtyard Session')).toBe(true);
    expect((await request.get(asset)).status()).toBe(404);
    const replacement = await request.get(`${publicUrl}/api/public/v1/events/demo-evening`);
    const replacementAsset = `${publicUrl}${(await replacement.json()).event.asset.src}`;

    const emergency = await login(browser, 'emergency', credentials);
    await action(emergency, 'Emergency suspend');
    await expect.poll(async () => (await request.get(detail)).status()).toBe(503);
    await action(emergency, 'Resume');
    await expect.poll(async () => (await request.get(detail)).status()).toBe(200);

    // Make the source unavailable without touching the projection or anchor.
    renameSync(file.source, `${file.source}.paused`);
    try {
      await expect.poll(async () => (await request.get(detail)).status(), { timeout: 38_000 }).toBe(503);
      expect((await request.get(replacementAsset)).status()).toBe(503);
    } finally {
      renameSync(`${file.source}.paused`, file.source);
    }
    await expect.poll(async () => (await request.get(detail)).status(), { timeout: 9000 }).toBe(200);

    const obsolete = join(root, 'obsolete-projection.sqlite');
    const db = database(file.projection, true);
    try { await backup(db, obsolete); } finally { db.close(); }
    const withdrawal = Date.now();
    await publisher.reload();
    await action(publisher, 'Withdraw', 2);
    await expect.poll(async () => (await request.get(detail)).status()).toBe(404);
    expect(Date.now() - withdrawal).toBeLessThan(60_000);
    for (const url of [publicUrl, listing, calendar, detail]) expect((await read(url)).body).not.toContain(event);
    expect((await request.get(replacementAsset)).status()).toBe(404);
    expect((await request.get(`${listing}&category=demo-music`)).status()).toBe(400);

    const writer = createAuthority(file.source);
    try { writer.setSyntheticStaff('synthetic-publisher', 'publisher', false); } finally { writer.close(); }
    await publisher.reload();
    await expect(publisher.getByRole('button', { name: 'Sign in' })).toBeVisible();
    cli('stop');
    if (process.env.PHASE08D_UNIX_PERMISSIONS === '1') {
      const reader = join(root, 'reader');
      const probe = `const assert = require('node:assert/strict');
        const fs = require('node:fs');
        const [projection, anchor, source, key, dir] = process.argv.slice(1);
        assert.equal(process.getuid(), 65534);
        for (const path of [projection, anchor]) {
          fs.closeSync(fs.openSync(path, 'r'));
          assert.throws(() => fs.openSync(path, 'r+'), {code: 'EACCES'});
        }
        for (const path of [source, key]) assert.throws(() => fs.openSync(path, 'r'), {code: 'EACCES'});
        assert.throws(() => fs.accessSync(dir, fs.constants.W_OK), {code: 'EACCES'});`;
      chmodSync(root, 0o711);
      chmodSync(reader, 0o755);
      chmodSync(file.projection, 0o644);
      chmodSync(file.anchor, 0o644);
      try {
        execFileSync('sudo', ['-n', 'setpriv', '--reuid=65534', '--regid=65534', '--clear-groups',
          process.execPath, '-e', probe, file.projection, file.anchor, file.source, file.key, reader], { stdio: 'inherit' });
      } finally {
        chmodSync(file.projection, 0o600);
        chmodSync(file.anchor, 0o600);
        chmodSync(reader, 0o700);
        chmodSync(root, 0o700);
      }
    }
    renameSync(obsolete, file.projection);
    cli('start');
    expect((await request.get(detail)).status()).toBe(404);
    expect((await request.get(replacementAsset)).status()).toBe(404);
  } finally {
    try { cli('stop'); } finally { rmSync(root, { force: true, recursive: true }); }
  }
});
