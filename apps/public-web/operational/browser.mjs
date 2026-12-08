import assert from 'node:assert/strict';
import { chromium } from '@playwright/test';

const publicOrigin = 'http://127.0.0.1:3191';
const adminOrigin = 'http://127.0.0.1:3194';
const slug = process.env.PHASE09B_TEST_SLUG;
const occurrence = process.env.PHASE09B_TEST_OCCURRENCE;
assert.match(slug, /^event-[0-9a-f]{32}$/);
assert.match(occurrence, /^[0-9a-f-]{36}$/);
const browser = await chromium.launch();
try {
  const visitor = await browser.newPage();
  visitor.setDefaultTimeout(10_000);
  await visitor.goto(publicOrigin + '/events?q=overnight');
  await visitor.getByRole('link', { name: 'Invented overnight performance' }).click();
  assert.equal(new URL(visitor.url()).pathname, '/events/' + slug);
  await visitor.getByText('From UGX 18,000', { exact: true }).waitFor();
  const image = visitor.getByRole('img', { name: 'Invented blue stage' });
  await image.waitFor();
  assert.equal(await image.evaluate(node => node.decode().then(() => node.naturalWidth)), 4);
  assert.doesNotMatch(await visitor.content(), /PHASE09B_PRIVATE_CANARY/);
  const staff = await browser.newContext();
  const cookie = Buffer.from(process.env.PHASE09B_TEST_SESSION, 'base64').toString();
  await staff.addCookies([{ url: adminOrigin, name: 'sessionid', value: cookie, httpOnly: true }]);
  const page = await staff.newPage();
  page.setDefaultTimeout(10_000);
  await page.goto(adminOrigin);
  const queue = page.waitForResponse(response => new URL(response.url()).pathname === '/api/v1/admin/public-events/');
  await page.getByRole('button', { name: 'Public event publication' }).click();
  const queueResponse = await queue;
  assert.equal(queueResponse.status(), 200);
  assert.ok((await queueResponse.json()).events.some(event => event.id === occurrence));
  await page.getByRole('heading', { name: 'Public event publication' }).waitFor();
  const selector = page.getByRole('combobox', { name: 'Occurrence', exact: true });
  await selector.selectOption(occurrence);
  await page.getByText(/Private stream sequence:/).waitFor();
  await page.getByRole('heading', { name: /Revision 1 · release/ }).waitFor();
} finally { await browser.close(); }
