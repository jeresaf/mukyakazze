import {expect, test} from '@playwright/test';

test('correcting either date clears export feedback and keeps import errors separate', async ({page}) => {
  await page.route('**/api/v1/admin/auth/session/', route => route.fulfill({json: {
    user: {display_name: 'Sample editor', roles: ['Editor']},
    security: {mode: 'off', strong: false, stage: null},
    permissions: {view_events: true, manage_events: true, create_events: true},
  }}));
  const requests: string[] = [];
  await page.route('**/api/v1/admin/events/**', route => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith('/workbook/export/')) {
      requests.push(url.search);
      return route.fulfill({body: 'Synthetic download', contentType: 'application/octet-stream'});
    }
    if (url.pathname.endsWith('/workbook/import/')) {
      return route.fulfill({status: 400, json: {message: 'Invalid worksheet'}});
    }
    return route.fulfill({json: {count: 0, results: [], active: 0, cancelled: 0, by_status: {}}});
  });
  await page.setViewportSize({width: 360, height: 800});
  await page.goto('/');
  await page.getByRole('button', {name: 'Menu', exact: true}).press('Enter');
  await page.getByRole('navigation', {name: 'Admin navigation'})
    .getByRole('button', {name: 'Excel import & export'}).press('Enter');
  const from = page.getByLabel('From editorial date');
  const to = page.getByLabel('To editorial date');
  const download = page.getByRole('button', {name: 'Download Excel report'});
  await from.fill('2026-12-22');
  await to.fill('2026-12-21');
  await download.press('Enter');
  await expect(to).toHaveAccessibleDescription('The end date must be on or after the start date.');
  await from.fill('2026-12-20');
  await expect(page.getByRole('alert')).toHaveCount(0);
  await expect(to).toHaveAccessibleDescription('');
  expect(requests).toEqual([]);
  await download.press('Enter');
  await expect(page.getByRole('status')).toContainText('Excel report download started.');
  expect(requests).toEqual(['?from=2026-12-20&to=2026-12-21']);
  await to.fill('2026-12-19');
  await expect(page.getByText('Excel report download started.')).toHaveCount(0);
  await page.getByLabel('Workbook', {exact: true}).setInputFiles({
    name: 'sample.xlsx', mimeType: 'application/octet-stream', buffer: Buffer.from('synthetic'),
  });
  await page.getByRole('button', {name: 'Preview workbook'}).press('Enter');
  await expect(page.getByRole('alert')).toBeVisible();
  await expect(to).toHaveAccessibleDescription('');
  await to.fill('2026-12-21');
  await expect(page.getByRole('alert')).toBeVisible();
});
