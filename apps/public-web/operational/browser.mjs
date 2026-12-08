import assert from 'node:assert/strict';
import { chromium } from '@playwright/test';

const publicOrigin = 'http://127.0.0.1:3191';
const adminOrigin = 'http://127.0.0.1:3194';
const slug = process.env.PHASE09B_TEST_SLUG;
assert.match(slug, /^event-[0-9a-f]{32}$/);
const browser = await chromium.launch();
try {
  const visitor = await browser.newPage();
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
  await page.goto(adminOrigin);
  await page.getByRole('button', { name: 'Public event publication' }).click();
  await page.getByRole('heading', { name: 'Public event publication' }).waitFor();
  const selector = page.getByLabel('Occurrence', { exact: true });
  await selector.getByRole('option', { name: 'Invented overnight performance' }).first().waitFor({ state: 'attached' });
  await selector.selectOption({ index: 1 });
  await page.getByText(/Private stream sequence:/).waitFor();
  await page.getByRole('heading', { name: /Revision 1 · release/ }).waitFor();
} finally { await browser.close(); }
