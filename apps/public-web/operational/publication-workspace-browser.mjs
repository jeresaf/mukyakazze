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
  await events.getByRole('button', { name: /^Awaiting preparation/ }).press('Enter');
  const search = page.getByRole('textbox', { name: 'Search by title' });
  await search.fill('phase 09e queue fixture');
  await search.press('Enter');
  await page.getByRole('button', { name: 'Open Phase 09E queue fixture 000 for publication review' }).waitFor();
  await page.getByRole('button', { name: 'Next page', exact: true }).press('Enter');
  await page.getByRole('button', { name: 'Open Phase 09E queue fixture 025 for publication review' }).waitFor();
  const queueTitle = page.getByRole('heading', { name: 'Events · Awaiting preparation' });
  assert.equal(await queueTitle.evaluate(heading => heading === document.activeElement), true);
  await page.getByRole('status').filter({ hasText: 'Page 2 · 25 results' }).waitFor();
  await search.clear();
  await search.press('Enter');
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

  if (process.env.PHASE09EF_EDITORIAL_WORKBOOK) {
    const editor = await browser.newContext({ viewport: { width: 390, height: 844 } });
    await editor.addCookies([{ url: origin, name: 'sessionid', value: process.env.PHASE09EF_EDITOR_SESSION, httpOnly: true }]);
    const workbook = await editor.newPage();
    workbook.setDefaultTimeout(5000);
    assert.equal((await workbook.goto(origin)).status(), 200);
    const editorNav = workbook.getByRole('navigation', { name: 'Admin navigation' });
    if (!await editorNav.isVisible()) await workbook.getByRole('button', { name: 'Menu', exact: true }).click();
    await editorNav.getByRole('button', { name: 'Weekly issues & picks' }).click();
    const download = workbook.waitForEvent('download');
    await workbook.getByRole('link', { name: 'Download editorial template' }).click();
    assert.equal((await download).suggestedFilename(), 'editorial-v1.xlsx');
    await workbook.getByLabel('Editorial workbook', { exact: true }).setInputFiles(process.env.PHASE09EF_EDITORIAL_WORKBOOK);
    await workbook.getByRole('button', { name: 'Preview editorial workbook' }).click();
    const commit = workbook.getByRole('button', { name: 'Commit editorial draft' });
    await commit.waitFor();
    assert.equal(await commit.isEnabled(), false);
    await workbook.getByRole('checkbox', { name: 'I reviewed this workbook and confirm the draft import.' }).check();
    await commit.click();
    await workbook.getByRole('heading', { name: 'Issue 900001', exact: true }).waitFor();
    const exported = workbook.waitForEvent('download');
    await workbook.getByRole('link', { name: 'Export editable editorial workbook' }).click();
    assert.equal((await exported).suggestedFilename(), 'editorial-v1.xlsx');
    await editor.close();
  }
} finally {
  await browser.close();
}
