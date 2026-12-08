import { expect, test, type Page } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { mkdtempSync, readFileSync, renameSync, rmSync, writeFileSync } from 'node:fs';
import { backup } from 'node:sqlite';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { database } from '../connector/storage.ts';
import { trustedHead } from '../connector/projection-store.ts';
import { magazinePaths, paths } from './common.ts';

const origin = 'http://127.0.0.1:3082';
const staff = origin + '/phase08d-staff';
const pub = 'http://127.0.0.1:3081';
const detail = pub + '/api/public/v1/editions/synthetic-weekly';
const eventDetail = pub + '/events/demo-evening';
const editionPage = pub + '/magazine/synthetic-weekly';
const privateMarker = 'SYNTHETIC_08D_PRIVATE_NOTE_AND_CONTACT';

function hostSample() {
  const cpu = readFileSync('/proc/stat', 'utf8').split('\n')[0].trim().split(/\s+/).slice(1, 9).map(Number);
  const availableKiB = Number(/MemAvailable:\s+(\d+)/.exec(readFileSync('/proc/meminfo', 'utf8'))?.[1]);
  return { total: cpu.reduce((a, b) => a + b, 0), idle: cpu[3] + cpu[4], availableKiB };
}

test('publishes, reads, verifies and revokes an invented weekly magazine through the public site', async ({ browser, page: visitor, request }) => {
  const root = mkdtempSync(join(tmpdir(), 'magazine-browser-'));
  const cli = (action: string) => execFileSync(process.execPath, ['--experimental-strip-types', 'demo/cli.ts', action, root],
    { timeout: 130_000, env: { ...process.env, PUBLIC_WEB_MAGAZINE_DEMO: '1' }, stdio: 'pipe' });
  const status = async (url: string) => {
    const response = await request.get(url);
    try { return response.status(); } finally { await response.dispose(); }
  };
  async function act(page: Page, label: string, ordinal?: number) {
    const container = ordinal ? page.locator('article').filter({ has: page.getByRole('heading', { name: new RegExp(`^Magazine revision ${ordinal} ·`) }) }) : page;
    const form = container.locator('form').filter({ has: page.getByRole('button', { name: label, exact: true }) });
    await form.getByLabel('Magazine reason').fill('Hosted synthetic review');
    if (label === 'Prepare magazine edition') {
      for (const name of ['Privacy', 'Rights', 'Redistribution', 'Accessibility']) await form.getByLabel(`${name} evidence`).fill('Synthetic review');
      await form.getByLabel('Reviewed synthetic PDF').check();
    }
    const response = page.waitForResponse(item => item.url() === staff + '/magazine' && item.request().method() === 'POST');
    await form.getByRole('button', { name: label, exact: true }).click();
    expect((await response).status()).toBe(303);
  }
  async function eventAction(page: Page, label: string, revision?: number) {
    const container = revision ? page.locator('article').filter({ hasText: `revision ${revision}` }) : page.locator('section');
    const form = container.locator('form[action$="/command"]').filter({ has: page.getByRole('button', { name: label, exact: true }) });
    await form.getByLabel('Reason').fill('Cross-surface synthetic qualification');
    if (label === 'Request publication') await form.getByLabel('Media rights reference').fill('Synthetic fixture');
    const [response] = await Promise.all([
      page.waitForResponse(item => item.url() === staff + '/command' && item.request().method() === 'POST'),
      form.getByRole('button', { name: label, exact: true }).click(),
    ]);
    expect(response.status()).toBe(303);
  }

  async function checkPublicPages(routes: string[]) {
    for (const width of [320, 360, 390, 768, 1024, 1440]) {
      await visitor.setViewportSize({ width, height: 900 });
      for (const url of routes) {
        await visitor.goto(url);
        await expect(visitor.getByRole('main')).toBeVisible();
        await expect(visitor.getByRole('heading', { level: 1 })).toHaveCount(1);
        expect(await visitor.evaluate(() => document.documentElement.scrollWidth), `${width}px ${url}`).toBeLessThanOrEqual(width);
        expect(await visitor.content()).not.toContain(privateMarker);
        if (width === 390) {
          const { violations } = await new AxeBuilder({ page: visitor }).analyze();
          expect(violations.map(({ id, nodes }) => ({ id, targets: nodes.map(node => node.target) })), url).toEqual([]);
        }
      }
    }
    console.log(`Public accessibility: ${routes.length} routes audited, ${routes.length * 6} responsive views checked`);
  }

  try {
    cli('start');
    const credentials = JSON.parse(readFileSync(join(root, 'private/credentials.json'), 'utf8'));
    async function login(role: string) {
      const page = await browser.newPage();
      await page.goto(staff);
      await page.getByLabel('Role').fill(role);
      await page.getByLabel('Password').fill(credentials[`synthetic-${role}`]);
      await page.getByRole('button', { name: 'Sign in' }).click();
      await expect(page.getByText(`Signed in as ${role}`)).toBeVisible();
      return page;
    }
    await expect.poll(() => status(pub + '/api/public/v1/editions')).toBe(200);
    await visitor.goto(pub + '/magazine');
    await expect(visitor.getByText('There is no current edition.')).toBeVisible();
    const registrar = await login('registrar');
    const verifier = await login('verifier');
    const preparer = await login('preparer');
    const publisher = await login('publisher');
    const emergency = await login('emergency');
    await eventAction(registrar, 'Register synthetic event');
    await verifier.reload();
    await eventAction(verifier, 'Verify');
    await preparer.reload();
    await eventAction(preparer, 'Request publication');
    const eventBefore = await request.get(eventDetail);
    expect(eventBefore.status()).toBe(404);
    await publisher.reload();
    await eventAction(publisher, 'Approve', 1);
    const eventReleased = performance.now();
    await eventAction(publisher, 'Release', 1);
    await expect.poll(() => status(eventDetail)).toBe(200);
    const eventPublicationMs = performance.now() - eventReleased;
    await act(preparer, 'Prepare magazine edition');
    expect(await status(detail)).toBe(404);
    await publisher.reload();
    const approveForm = publisher.locator('form[action$="/magazine"]').filter({
      has: publisher.getByRole('button', { name: 'Approve magazine edition', exact: true }),
    });
    const csrf = await approveForm.locator('input[name="csrf"]').inputValue();
    const nonce = await approveForm.locator('input[name="nonce"]').inputValue();
    for (const [postOrigin, token] of [[origin, 'invalid'], ['http://invalid.test', csrf]]) {
      const denied = await publisher.request.post(staff + '/magazine', {
        headers: { origin: postOrigin },
        form: { kind: 'approve', number: '1', reason: 'Synthetic denial probe', csrf: token, nonce },
      });
      expect(denied.status()).toBe(403);
    }
    await act(publisher, 'Approve magazine edition', 1);
    expect(await status(detail)).toBe(404);
    const magazineReleased = performance.now();
    await act(publisher, 'Release magazine edition', 1);
    await expect.poll(() => status(detail)).toBe(200);
    const magazinePublicationMs = performance.now() - magazineReleased;
    const { edition } = await (await request.get(detail)).json();

    await visitor.setViewportSize({ width: 390, height: 844 });
    await visitor.goto(pub);
    await visitor.keyboard.press('Tab');
    await expect(visitor.getByRole('link', { name: 'Skip to content' })).toBeFocused();
    await visitor.keyboard.press('Enter');
    await expect(visitor.getByRole('main')).toBeFocused();
    const menu = visitor.locator('.mobile-nav summary');
    await menu.focus();
    await visitor.keyboard.press('Enter');
    await expect(visitor.getByRole('navigation', { name: 'Main' })).toBeVisible();
    await visitor.keyboard.press('Tab');
    await visitor.keyboard.press('Escape');
    await expect(menu).toBeFocused();
    await expect(visitor.getByRole('navigation', { name: 'Main' })).toHaveCount(0);
    await visitor.keyboard.press('Enter');
    await visitor.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Magazine' }).click();
    await visitor.getByRole('link', { name: 'Synthetic Kampala Weekly' }).click();
    await expect(visitor.getByRole('link', { name: 'Synthetic Courtyard Session' })).toHaveAttribute('href', '/events/demo-evening');
    const download = await visitor.getByRole('link', { name: 'Download PDF' }).getAttribute('href');
    expect(download).toBeTruthy();
    const asset = pub + download;
    const response = await request.get(asset);
    expect(response.status()).toBe(200);
    expect(response.headers()['content-type']).toBe('application/pdf');
    expect(response.headers()['cache-control']).toContain('no-store');
    const bytes = await response.body();
    expect(response.headers()['content-length']).toBe(String(bytes.length));
    expect(bytes.subarray(0, 5).toString()).toBe('%PDF-');
    expect(createHash('sha256').update(bytes).digest('hex')).toBe(edition.download.sha256);
    const head = await request.head(asset);
    expect(head.status()).toBe(200);
    expect(head.headers()['content-length']).toBe(String(bytes.length));
    expect(await head.body()).toHaveLength(0);
    expect((await request.get(asset, { headers: { range: 'bytes=0-5' } })).status()).toBe(416);
    await visitor.getByRole('link', { name: 'Read online' }).click();
    await expect(visitor.getByRole('navigation', { name: 'Table of contents' })).toBeVisible();
    await expect(visitor.getByRole('heading', { name: 'From the editors' })).toBeVisible();
    const contents = visitor.getByRole('navigation', { name: 'Table of contents' }).getByRole('link', { name: 'From the editors' });
    await contents.focus();
    await visitor.keyboard.press('Enter');
    await expect(visitor).toHaveURL(/#section-1$/);
    await visitor.setViewportSize({ width: 320, height: 844 });
    expect(await visitor.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
    await visitor.emulateMedia({ reducedMotion: 'reduce' });
    expect(await visitor.evaluate(() => matchMedia('(prefers-reduced-motion: reduce)').matches)).toBe(true);
    await visitor.addStyleTag({ content: '*{line-height:1.5!important;letter-spacing:.12em!important;word-spacing:.16em!important}p{margin-bottom:2em!important}' });
    expect(await visitor.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
    await expect(visitor.getByRole('heading', { name: 'From the editors' })).toBeVisible();
    await visitor.emulateMedia({ reducedMotion: 'no-preference' });

    const occurrence = JSON.parse(readFileSync(paths(root).eventDate, 'utf8'));
    const listing = pub + '/events?category=demo-music&q=courtyard';
    await checkPublicPages([pub, listing, pub + '/calendar?month=' + occurrence.slice(0, 7),
      eventDetail, pub + '/magazine', editionPage, editionPage + '/reading', pub + '/events?q=no-synthetic-match']);
    await expect(visitor.getByRole('heading', { name: 'No matching events' })).toBeVisible();

    const hostBefore = hostSample();
    const samples: number[] = [];
    for (let wave = 0; wave < 12; wave++) {
      await Promise.all([pub, listing, editionPage + '/reading', asset].map(async url => {
        const started = performance.now();
        const res = await request.get(url);
        try {
          expect(res.status()).toBe(200);
          const body = await res.body();
          if (url === asset) expect(createHash('sha256').update(body).digest('hex')).toBe(edition.download.sha256);
          samples.push(performance.now() - started);
        } finally { await res.dispose(); }
      }));
    }
    const hostAfter = hostSample();
    const freshnessMs = [paths(root).anchor, magazinePaths(root).anchor].map(path => {
      const store = database(path, true);
      try {
        const head = trustedHead(store);
        expect(head).toBeTruthy();
        return Date.now() - head!.issuedAt;
      } finally { store.close(); }
    });
    for (const age of freshnessMs) expect(age).toBeLessThan(30_000);
    samples.sort((a, b) => a - b);
    console.log(`Phase 08F mixed workload ${JSON.stringify({
      requests: samples.length, successful: samples.length, verifiedPdfs: 12,
      p50Ms: Math.round(samples[Math.ceil(samples.length * .5) - 1]),
      p95Ms: Math.round(samples[Math.ceil(samples.length * .95) - 1]),
      maxMs: Math.round(samples.at(-1)!),
      eventPublicationMs: Math.round(eventPublicationMs), magazinePublicationMs: Math.round(magazinePublicationMs),
      freshnessMs, hostCpuPercent: Math.round(100 * (1 - (hostAfter.idle - hostBefore.idle) / (hostAfter.total - hostBefore.total))),
      hostAvailableKiB: [hostBefore.availableKiB, hostAfter.availableKiB],
    })}`);

    await emergency.reload();
    await eventAction(emergency, 'Emergency suspend');
    await expect.poll(() => status(eventDetail)).toBe(503);
    expect(await status(asset)).toBe(200);
    await visitor.goto(editionPage);
    await expect(visitor.getByRole('link', { name: 'Synthetic Courtyard Session' })).toHaveCount(0);
    await eventAction(emergency, 'Resume');
    await expect.poll(() => status(eventDetail)).toBe(200);
    await act(emergency, 'Suspend magazine');
    await expect.poll(() => status(detail)).toBe(503);
    expect(await status(eventDetail)).toBe(200);
    await visitor.goto(editionPage);
    await expect(visitor.getByText('Magazine temporarily unavailable.')).toBeVisible();
    expect((await new AxeBuilder({ page: visitor }).analyze()).violations).toEqual([]);
    await act(emergency, 'Resume magazine');
    await expect.poll(() => status(detail)).toBe(200);

    await preparer.reload();
    await act(preparer, 'Prepare magazine edition');
    await publisher.reload();
    await act(publisher, 'Approve magazine edition', 2);
    await act(publisher, 'Release magazine edition', 2);
    await expect.poll(() => status(asset)).toBe(404);
    expect((await request.head(asset)).status()).toBe(404);
    const replacement = (await (await request.get(detail)).json()).edition;
    const replacementUrl = `${pub}/api/public/v1/edition-assets/${replacement.id}/${replacement.revision}/${replacement.download.id}`;
    expect(await status(replacementUrl)).toBe(200);

    const stores = magazinePaths(root);
    const file = join(stores.derivatives, `${replacement.id}-${replacement.revision}-${replacement.download.id}`);
    renameSync(file, file + '.original');
    try {
      const corrupt = readFileSync(file + '.original');
      corrupt[corrupt.length - 1] ^= 1;
      writeFileSync(file, corrupt, { flag: 'wx', mode: 0o400 });
      expect(await status(replacementUrl)).toBe(404);
      expect(await status(eventDetail)).toBe(200);
    } finally {
      renameSync(file + '.original', file);
    }
    expect(await status(replacementUrl)).toBe(200);
    const obsolete = join(root, 'obsolete-magazine.sqlite');
    const activeProjection = database(stores.projection, true);
    try { await backup(activeProjection, obsolete); } finally { activeProjection.close(); }

    const source = stores.source;
    renameSync(source, source + '.paused');
    try {
      await expect.poll(() => status(detail), { timeout: 38_000 }).toBe(503);
      expect(await status(replacementUrl)).toBe(503);
      expect(await status(pub + '/api/public/v1/events')).toBe(200);
    } finally {
      renameSync(source + '.paused', source);
    }
    await expect.poll(() => status(replacementUrl), { timeout: 9000 }).toBe(200);
    const withdrawn = performance.now();
    await act(publisher, 'Withdraw magazine edition', 2);
    await expect.poll(() => status(replacementUrl)).toBe(404);
    expect((await request.head(replacementUrl)).status()).toBe(404);
    for (const url of [detail, detail + '/reading', pub + '/magazine/synthetic-weekly',
      pub + '/magazine/synthetic-weekly/reading']) {
      const removed = await request.get(url);
      expect(removed.status()).toBe(404);
      expect(await removed.text()).not.toContain(edition.title);
    }
    const landing = await request.get(pub + '/magazine');
    expect(landing.status()).toBe(200);
    expect(landing.headers()['cache-control']).toContain('no-store');
    expect(await landing.text()).not.toContain(edition.title);
    expect((await (await request.get(pub + '/api/public/v1/editions')).json()).editions).toEqual([]);
    const elapsed = performance.now() - withdrawn;
    expect(elapsed).toBeLessThan(60_000);
    console.log(`Magazine withdrawal confirmed across public surfaces in ${Math.round(elapsed)} ms`);
    cli('stop');
    renameSync(obsolete, stores.projection);
    cli('start');
    await expect.poll(() => status(detail)).toBe(404);
    expect(await status(replacementUrl)).toBe(404);

    cli('stop');
    const anchor = stores.anchor;
    renameSync(anchor, anchor + '.missing');
    cli('start');
    expect(await status(pub + '/api/public/v1/events')).toBe(200);
    expect(await status(detail)).toBe(503);
    expect(await status(replacementUrl)).toBe(503);
    expect(JSON.parse(cli('status').toString())).toMatchObject({ reader: true, magazine: false });
    cli('stop');
    renameSync(anchor + '.missing', anchor);
    const eventAnchor = paths(root).anchor;
    renameSync(eventAnchor, eventAnchor + '.missing');
    cli('start');
    await expect.poll(() => status(detail)).toBe(404);
    expect(await status(eventDetail)).toBe(503);
    expect(await status(replacementUrl)).toBe(404);
    expect(JSON.parse(cli('status').toString())).toMatchObject({ reader: false, magazine: true });
  } finally {
    try { cli('stop'); } finally { rmSync(root, { force: true, recursive: true }); }
  }
});
