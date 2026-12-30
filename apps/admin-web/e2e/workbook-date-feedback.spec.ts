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
      const attemptNumber = requests.length;
      const contentType = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';
      if (attemptNumber === 1) return route.fulfill({contentType: 'text/html', body: '<h1>Sign in</h1>'});
      if (attemptNumber === 2) return route.fulfill({contentType, body: ''});
      if (attemptNumber === 3) return route.fulfill({contentType, body: 'Invalid workbook'});
      return route.fulfill({contentType, body: Buffer.from([80, 75, 3, 4, 1])});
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
  await expect(to).toBeFocused();
  await from.fill('2026-12-20');
  await expect(page.getByRole('alert')).toHaveCount(0);
  await expect(to).toHaveAccessibleDescription('');
  expect(requests).toEqual([]);
  const downloads: string[] = [];
  page.on('download', file => downloads.push(file.suggestedFilename()));
  for (let attempt = 1; attempt <= 3; attempt++) {
    await download.press('Enter');
    await expect.poll(() => requests.length).toBe(attempt);
    await expect(download).toBeEnabled();
    await expect(download).toBeFocused();
    await expect(download).toHaveAccessibleDescription(/No Excel file was downloaded/);
    await expect(page.getByRole('alert')).toContainText('No Excel file was downloaded.');
    await expect(page.getByText(/download started/)).toHaveCount(0);
    expect(downloads).toEqual([]);
  }
  await download.press('Enter');
  await expect(page.getByRole('status')).toContainText('Excel report download started.');
  await expect(download).toBeFocused();
  await expect(download).toHaveAccessibleDescription('');
  expect(requests).toEqual(Array(4).fill('?from=2026-12-20&to=2026-12-21'));
  await to.fill('2026-12-19');
  await expect(page.getByText('Excel report download started.')).toHaveCount(0);
  await page.getByLabel('Workbook', {exact: true}).setInputFiles({
    name: 'sample.xlsx', mimeType: 'application/octet-stream', buffer: Buffer.from('synthetic'),
  });
  await page.getByRole('button', {name: 'Preview workbook'}).press('Enter');
  await expect(page.getByRole('alert')).toBeVisible();
  const preview = page.getByRole('button', {name: 'Preview workbook'});
  const file = page.getByLabel('Workbook', {exact: true});
  await expect(preview).toBeFocused();
  await expect(preview).toHaveAccessibleDescription(/Invalid worksheet/);
  await expect(file).toHaveAccessibleDescription(/XLSX only.*Invalid worksheet/);
  await expect(to).toHaveAccessibleDescription('');
  await to.fill('2026-12-21');
  await expect(page.getByRole('alert')).toBeVisible();
  await file.setInputFiles([]);
  await expect(preview).toHaveAccessibleDescription('');
  await expect(file).not.toHaveAccessibleDescription(/Invalid worksheet/);
});

for (const status of [200, 403] as const) {
  test(`delayed export (${status}) respects keyboard navigation away from the form`, async ({page}) => {
    await page.route('**/api/v1/admin/auth/session/', route => route.fulfill({json: {
      user: {display_name: 'Sample editor', roles: ['Editor']},
      security: {mode: 'off', strong: false, stage: null},
      permissions: {view_events: true, manage_events: true, create_events: true},
    }}));
    await page.route('**/api/v1/admin/events/**', route => route.fulfill({json: {
      count: 0, results: [], active: 0, cancelled: 0, by_status: {},
    }}));
    const navigation = page.getByRole('navigation', {name: 'Admin navigation'})
      .getByRole('button', {name: 'Excel import & export'});
    await page.route('**/api/v1/admin/events/workbook/export/**', async route => {
      await navigation.focus();
      if (status === 403) return route.fulfill({status});
      return route.fulfill({status,
        contentType: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        body: Buffer.from([80, 75, 3, 4, 1]),
      });
    });
    await page.goto('/');
    await navigation.press('Enter');
    const download = page.getByRole('button', {name: 'Download Excel report'});
    await download.press('Enter');
    if (status === 403) {
      await expect(download).toHaveAccessibleDescription(/Export failed/);
    } else {
      await expect(page.getByRole('status')).toContainText('Excel report download started.');
    }
    await expect(navigation).toBeFocused();
  });
}
