import assert from 'node:assert/strict';
import { chromium } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';

const origin = 'http://127.0.0.1:3191';
const slug = process.env.PHASE09C_TEST_SLUG;
const eventSlug = process.env.PHASE09E_EVENT_SLUG;
assert.match(slug, /^weekly-[0-9a-f]{32}$/);
assert.match(eventSlug, /^event-[0-9a-f]{32}$/);
const browser = await chromium.launch();
async function scan(page) {
  const { violations } = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa']).analyze();
  assert.deepEqual(violations.map(({ id, nodes }) => ({ id, targets: nodes.map(node => node.target) })), []);
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
  assert.doesNotMatch(await page.content(), /PHASE09C_PRIVATE_CANARY/);
}
try {
  const context = await browser.newContext({ viewport: { width: 375, height: 812 } });
  const page = await context.newPage();
  page.setDefaultTimeout(5000);
  assert.equal((await page.goto(origin + '/events?q=independent')).status(), 200);
  const event = page.getByRole('link', { name: 'Invented independent performance' });
  await event.waitFor();
  await scan(page);
  await event.press('Enter');
  await page.waitForURL(origin + '/events/' + eventSlug);
  await page.getByRole('heading', { level: 1, name: 'Invented independent performance' }).waitFor();
  const poster = page.getByRole('img', { name: 'Blue stage illustration' });
  assert.equal(await poster.evaluate(image => image.decode().then(() => image.naturalWidth)), 40);
  await scan(page);
  assert.equal((await page.goto(origin + '/magazine')).status(), 200);
  await page.getByRole('link', { name: /Nuit du Café/ }).click();
  assert.equal(new URL(page.url()).pathname, '/magazine/' + slug);
  const cover = page.getByRole('img', { name: /Nuit du Café/ });
  assert.equal(await cover.evaluate(image => image.decode().then(() => image.naturalWidth)), 640);
  await page.getByRole('link', { name: 'Read online' }).click();
  await page.getByRole('navigation', { name: 'Table of contents' }).waitFor();
  await page.getByRole('heading', { name: 'Musique' }).waitFor();
  await scan(page);
} finally {
  await browser.close();
}
