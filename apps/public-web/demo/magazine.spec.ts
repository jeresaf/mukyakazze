import { expect, test, type Page } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { mkdtempSync, readFileSync, renameSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const origin = 'http://127.0.0.1:3082';
const staff = origin + '/phase08d-staff';
const pub = 'http://127.0.0.1:3081';
const detail = pub + '/api/public/v1/editions/synthetic-weekly';

test('publishes, reads, verifies and revokes an invented weekly magazine through the public site', async ({ browser, page: visitor, request }) => {
  const root = mkdtempSync(join(tmpdir(), 'magazine-browser-'));
  const cli = (action: string) => execFileSync(process.execPath, ['--experimental-strip-types', 'demo/cli.ts', action, root],
    { timeout: 130_000, env: { ...process.env, PUBLIC_WEB_MAGAZINE_DEMO: '1' }, stdio: 'pipe' });
  const status = async (url: string) => (await request.get(url)).status();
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
    const preparer = await login('preparer');
    const publisher = await login('publisher');
    await act(preparer, 'Prepare magazine edition');
    expect(await status(detail)).toBe(404);
    await publisher.reload();
    await act(publisher, 'Approve magazine edition', 1);
    expect(await status(detail)).toBe(404);
    await act(publisher, 'Release magazine edition', 1);
    await expect.poll(() => status(detail)).toBe(200);
    const { edition } = await (await request.get(detail)).json();

    await visitor.setViewportSize({ width: 390, height: 844 });
    await visitor.goto(pub);
    await visitor.locator('.mobile-nav summary').click();
    await visitor.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Magazine' }).click();
    await visitor.getByRole('link', { name: 'Synthetic Kampala Weekly' }).click();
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
    await visitor.setViewportSize({ width: 320, height: 844 });
    expect(await visitor.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
    const a11y = await new AxeBuilder({ page: visitor }).analyze();
    expect(a11y.violations).toEqual([]);
    await visitor.setViewportSize({ width: 1280, height: 900 });
    await expect(visitor.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Magazine' })).toBeVisible();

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

    const source = join(root, 'private/magazine-source.sqlite');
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
    cli('start');
    await expect.poll(() => status(detail)).toBe(404);
    expect(await status(replacementUrl)).toBe(404);

    cli('stop');
    const anchor = join(root, 'reader/magazine-anchor.sqlite');
    renameSync(anchor, anchor + '.missing');
    cli('start');
    expect(await status(pub + '/api/public/v1/events')).toBe(200);
    expect(await status(detail)).toBe(503);
    expect(await status(replacementUrl)).toBe(503);
    expect(JSON.parse(cli('status').toString())).toMatchObject({ reader: true, magazine: false });
  } finally {
    try { cli('stop'); } finally { rmSync(root, { force: true, recursive: true }); }
  }
});
