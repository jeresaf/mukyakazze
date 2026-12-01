import {randomUUID} from 'node:crypto';
import {resolve} from 'node:path';
import {expect, test} from '@playwright/test';
import {openScreen, signIn} from './staff';

const fixture = (file: string) => resolve('..', '..', '.local', 'phase07e-fixtures', file);

test('editor reviews workbook blockers, commits a draft and downloads the report', async ({page}) => {
  await signIn(page, 'phase07e-editor@example.test');
  await openScreen(page, 'Excel import & export');
  const upload = page.getByLabel('Workbook', {exact: true});
  const preview = page.getByRole('button', {name: 'Preview workbook', exact: true});
  for (const [file, expected] of [
    ['formula.xlsx', /Formulas are not permitted/],
    ['duplicate.xlsx', /duplicate/i],
  ] as const) {
    await upload.setInputFiles(fixture(file));
    await preview.click();
    await expect(page.getByRole('table', {name: 'Workbook row validation'}).getByText(expected).first()).toBeVisible();
    await expect(page.getByRole('button', {name: /Import .* drafts/})).toHaveCount(0);
  }
  await upload.setInputFiles(fixture('valid.xlsx'));
  await preview.click();
  await expect(page.getByRole('status').filter({hasText: '1 of 1 rows ready.'})).toBeVisible();
  await expect(page.getByText('Start: 2026-12-12T00:30:00+03:00')).toBeVisible();
  await page.getByRole('checkbox', {name: /reviewed these real-data rows/}).check();
  await page.getByRole('button', {name: 'Import 1 drafts'}).click();
  await expect(page.getByRole('status').filter({hasText: '1 event drafts imported.'})).toBeVisible();

  await page.getByLabel('From editorial date').fill('2026-12-11');
  const endDate = page.getByLabel('To editorial date');
  await endDate.fill('2026-12-10');
  const exportReport = page.getByRole('button', {name: 'Download Excel report'});
  await exportReport.click();
  await expect(endDate).toHaveAccessibleDescription('The end date must be on or after the start date.');
  await endDate.fill('2026-12-11');
  const download = page.waitForEvent('download');
  await exportReport.click();
  expect((await download).suggestedFilename()).toBe('mukyakazze-event-report.xlsx');
  await expect(page.getByRole('status').filter({hasText: 'Excel report download started.'})).toBeVisible();
});

test('editor archives a sponsor with confirmation and uploads private media', async ({page, request}) => {
  await signIn(page, 'phase07e-editor@example.test');
  await openScreen(page, 'Sponsors');
  const suffix = randomUUID().slice(0, 8);
  const sponsor = `Phase 07E synthetic sponsor ${suffix}`;
  await page.getByLabel('Name', {exact: true}).fill(sponsor);
  await page.getByRole('button', {name: 'Add sponsor', exact: true}).click();
  const row = page.getByRole('row').filter({hasText: sponsor});
  await row.getByRole('button', {name: 'Archive', exact: true}).click();
  const dialog = page.getByRole('dialog', {name: 'Archive this record?'});
  await dialog.getByRole('button', {name: 'Cancel'}).press('Enter');
  await expect(row.getByRole('button', {name: 'Archive', exact: true})).toBeFocused();
  await row.getByRole('button', {name: 'Archive', exact: true}).click();
  await dialog.getByRole('button', {name: 'Archive', exact: true}).click();
  await expect(page.getByRole('status').filter({hasText: 'Record archived.'})).toBeVisible();
  await page.getByLabel('Status', {exact: true}).selectOption('archived');
  await row.getByRole('button', {name: 'Restore', exact: true}).click();
  await page.getByRole('dialog', {name: 'Restore this record?'}).getByRole('button', {name: 'Restore'}).click();
  await expect(page.getByRole('status').filter({hasText: 'Record restored.'})).toBeVisible();

  await openScreen(page, 'Media library');
  const poster = `Phase 07E synthetic poster ${suffix}`;
  await page.getByLabel('Name', {exact: true}).fill(poster);
  await page.getByLabel('Alternative text').fill('Solid yellow synthetic poster');
  await page.getByLabel('Image file').setInputFiles({
    name: 'invalid.png', mimeType: 'image/png', buffer: Buffer.from('invalid image'),
  });
  const upload = page.getByRole('button', {name: 'Upload image', exact: true});
  await upload.click();
  await expect(page.getByRole('alert')).toBeVisible();
  await page.getByLabel('Image file').setInputFiles(fixture('synthetic-poster.png'));
  await upload.click();
  await expect(page.getByRole('status').filter({hasText: 'Image uploaded.'})).toBeVisible();
  const card = page.getByRole('article').filter({has: page.getByRole('heading', {name: poster, exact: true})});
  const image = card.getByRole('img', {name: 'Solid yellow synthetic poster'});
  await expect(image).toBeVisible();
  const src = await image.getAttribute('src');
  if (!src) throw new Error('The uploaded image has no private content link.');
  expect((await page.request.get(src)).ok()).toBe(true);
  expect((await request.get(src)).ok()).toBe(false);
});
