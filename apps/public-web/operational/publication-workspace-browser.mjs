import assert from 'node:assert/strict';
import { chromium } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';

const origin = 'http://127.0.0.1:3194';
const browser = await chromium.launch();
try {
  const staff = await browser.newContext({ viewport: { width: 390, height: 844 } });
  await staff.addCookies([{ url: origin, name: 'sessionid', value: process.env.PHASE09D_SESSION, httpOnly: true }]);
  const page = await staff.newPage();
  page.setDefaultTimeout(5000);
  assert.equal((await page.goto(origin)).status(), 200);
  const navigation = page.getByRole('navigation', { name: 'Admin navigation' });
  if (!await navigation.isVisible()) await page.getByRole('button', { name: 'Menu', exact: true }).click();
  await navigation.getByRole('button', { name: 'Public publication management' }).click();
  const events = page.getByRole('group', { name: 'Events queues' });
  await events.getByRole('button', { name: 'Released at source (1)', exact: true }).click();
  const opener = page.getByRole('button', { name: 'Open Invented independent performance for publication review' });
  await opener.click();
  const revision = page.getByRole('heading', { name: /Revision 1 · release/ });
  await revision.waitFor();
  await page.getByLabel('withdraw reason').fill('Confirm dialog rehearsal');
  await page.getByRole('button', { name: 'Withdraw revision' }).press('Enter');
  const confirm = page.getByRole('dialog', { name: 'Confirm withdraw?' });
  await confirm.getByRole('button', { name: 'Cancel' }).press('Escape');
  await confirm.waitFor({ state: 'hidden' });
  await page.getByRole('button', { name: 'Close candidate' }).click();
  assert.equal(await opener.evaluate(button => button === document.activeElement), true);
  const magazine = page.getByRole('group', { name: 'Magazine queues' });
  await magazine.getByRole('button', { name: 'Released at source (1)', exact: true }).click();
  await page.getByRole('button', { name: /Open Nuit du Café/ }).click();
  await page.getByText('Custody manifest', { exact: true }).waitFor();
  await page.getByRole('button', { name: 'Close candidate' }).click();
  const { violations } = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa']).analyze();
  assert.deepEqual(violations.map(({ id, nodes }) => ({ id, targets: nodes.map(node => node.target) })), []);
  assert.doesNotMatch(await page.content(), /PHASE09C_PRIVATE_CANARY/);
} finally {
  await browser.close();
}
