import {readFileSync} from 'node:fs';
import {readFile} from 'node:fs/promises';
import AxeBuilder from '@axe-core/playwright';
import {expect, test} from '@playwright/test';

const workbook = Buffer.from(readFileSync(new URL('./fixtures/operational-report.xlsx.b64', import.meta.url), 'utf8'), 'base64');

for (const role of ['Editor', 'Administrator']) test(role + ' report runs retain keyboard focus and announce results without duplicate submissions', async ({page}) => {
  let requests = 0;
  let release!: () => void;
  const pending = new Promise<void>(resolve => { release = resolve; });
  await page.route('**/api/v1/admin/auth/session/', route => route.fulfill({json: {
    user: {display_name: 'Sample ' + role, roles: [role]},
    security: {mode: 'off', strong: false, stage: null},
    permissions: {view_events: true, manage_events: true},
  }}));
  await page.route('**/api/v1/admin/events/**', route => route.fulfill({json: {
    count: 0, results: [], active: 0, cancelled: 0, by_status: {SUBMITTED: 0, UNDER_REVIEW: 0},
  }}));
  await page.route('**/api/v1/admin/reports/?*', async route => {
    const query = new URL(route.request().url()).searchParams;
    const attempt = ++requests;
    if (attempt === 2) await pending;
    if (attempt === 3) return route.fulfill({status: 400, json: {message: 'Narrow the report dates.'}});
    return route.fulfill({json: {
      from: query.get('from'), to: query.get('to'), active: 2, cancelled: 1,
      by_status: [{label: 'VERIFIED', count: 1}, {label: 'UNDER_REVIEW', count: 1}],
      categories: [{id: 'music', label: 'Live_music', count: 2}],
      areas: [{id: 'central', label: 'Kampala / Area_1', count: 2}], by_date: [],
      venues: [{id: 'a', label: 'Room_7 / Area_1', count: 1}, {id: 'b', label: 'Room 7 / Area_1', count: 1}],
      verification: {completed_cycles: 0, mean_hours: null, actions: []}, staff: role === 'Editor' ? null : [{id: 'synthetic', label: 'Sample staff', creator_occurrences: 2,
        current_submissions: 1, collection_assignments: 1, review_assignments: 0, verify_actions: 0},
        {id: 'staff-a', label: 'Shared name', creator_occurrences: 0, current_submissions: 0,
          collection_assignments: 0, review_assignments: 1, verify_actions: 0},
        {id: 'staff-b', label: 'Shared  name', creator_occurrences: 0, current_submissions: 0,
          collection_assignments: 1, review_assignments: 0, verify_actions: 0}],
      issues: [{number: 1, week_start: query.get('from'), state: 'DRAFT', ready: false,
        checks_passed: 2, checks_total: 4, selected: 2, picks: 1, paid_disclosures: 0}],
    }});
  });
  let exports = 0;
  await page.route('**/api/v1/admin/reports/export/?*', route => {
    exports++;
    const attemptNumber = exports;
    const contentType = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';
    if (attemptNumber === 1) return route.fulfill({contentType: 'text/html', body: '<h1>Sign in</h1>'});
    if (attemptNumber === 2) return route.fulfill({contentType, body: ''});
    if (attemptNumber === 3) return route.fulfill({contentType, body: workbook.subarray(0, workbook.length - 22)});
    return route.fulfill({contentType, body: workbook});
  });
  await page.setViewportSize({width: 360, height: 800});
  // Inspect the first DOM exposure, before a retrying locator can mask a focus gap.
  await page.addInitScript(() => {
    const observer = new MutationObserver(() => {
      for (const table of document.querySelectorAll('.table-scroll > .report-table')) {
        const region = table.parentElement!;
        if (region.scrollWidth > region.clientWidth && !region.dataset.firstFocus) {
          region.dataset.firstFocus = String(region.tabIndex);
        }
      }
    });
    observer.observe(document, {childList: true, subtree: true});
  });
  await page.goto('/');
  await page.getByRole('button', {name: 'Menu', exact: true}).press('Enter');
  await page.getByRole('navigation', {name: 'Admin navigation'})
    .getByRole('button', {name: 'Reports & analytics'}).press('Enter');
  const run = page.getByRole('button', {name: 'Run report'});
  const download = page.getByRole('button', {name: 'Download Excel report'});
  await expect(download).toBeEnabled();
  await run.press('Enter');
  try {
    await expect.poll(() => requests).toBe(2);
    await expect(run).toBeFocused();
    await expect(run).toBeDisabled();
    await expect(download).toBeDisabled();
    await page.keyboard.press('Enter');
    await page.keyboard.press('Space');
    await expect(page.getByRole('status')).toContainText('Working');
  } finally {
    release();
  }
  await expect(page.getByRole('status')).toContainText('2 active, 1 cancelled');
  await expect(run).toBeFocused();
  await expect(download).toBeEnabled();
  expect(requests).toBe(2);
  // Keep distinct catalogue labels identical to the workbook, even when
  // replacing an underscore with a space would collapse two venue names.
  for (const label of ['Live_music', 'Kampala / Area_1', 'Room_7 / Area_1', 'Room 7 / Area_1', 'UNDER REVIEW']) {
    await expect(page.getByText(label, {exact: true})).toHaveCount(1);
  }
  const table = page.getByRole('region', {name: 'Weekly editorial reports'});
  await expect(table).toBeVisible();
  await expect(table).toHaveAttribute('tabindex', '0');
  await expect(table.getByRole('rowheader', {name: '1', exact: true})).toBeVisible();
  const staff = page.getByRole('region', {name: 'Staff activity'});
  await expect(table).toHaveAttribute('data-first-focus', '0');
  if (role === 'Administrator') {
    await expect(staff).toHaveAttribute('data-first-focus', '0');
    const name = staff.getByRole('rowheader', {name: 'Sample staff', exact: true});
    await expect(name).toBeVisible();
    await expect(name).toHaveCSS('overflow-wrap', 'anywhere');
    for (const [id, counts] of [['staff-a', ['0', '0', '0', '1', '0']], ['staff-b', ['0', '0', '1', '0', '0']]] as const) {
      const header = staff.getByRole('rowheader', {name: 'Shared name Staff ID: ' + id, exact: true});
      await expect(header).toBeVisible();
      await expect(staff.getByRole('row').filter({has: page.getByRole('rowheader', {name: new RegExp(id)})})
        .getByRole('cell')).toHaveText([...counts]);
    }
    await staff.press('ArrowRight');
    await expect.poll(() => staff.evaluate(element => element.scrollLeft)).toBeGreaterThan(0);
  } else {
    await expect(page.getByRole('table', {name: 'Staff activity'})).toHaveCount(0);
    await expect(page.getByText(/Staff ID:|Shared name/)).toHaveCount(0);
  }
  await table.press('ArrowRight');
  await expect.poll(() => table.evaluate(element => element.scrollLeft)).toBeGreaterThan(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
  expect((await new AxeBuilder({page}).analyze()).violations).toEqual([]);
  // Column labels must remain readable even when narrower fonts fit one letter per line.
  await page.setViewportSize({width: 414, height: 800});
  await expect(table).toBeVisible();
  await expect(table.getByRole('columnheader', {name: 'Selected'})).toHaveCSS('overflow-wrap', 'normal');
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(414);
  await page.setViewportSize({width: 1280, height: 800});
  await expect(page.getByRole('table', {name: 'Weekly editorial reports'})).toBeVisible();
  await expect(table).toHaveCount(0);
  await page.setViewportSize({width: 360, height: 800});
  await expect(table).toBeVisible();
  const preset = page.getByRole('button', {name: 'Last 7 days'});
  await preset.press('Enter');
  await expect(page.getByRole('alert')).toContainText('Narrow the report dates.');
  await expect(preset).toBeFocused();
  await expect(download).toBeDisabled();
  await expect(page.getByRole('status')).toBeEmpty();
  await run.press('Enter');
  await expect(download).toBeEnabled();
  await expect(page.getByRole('alert')).toHaveCount(0);
  expect(requests).toBe(4);
  const downloads: string[] = [];
  page.on('download', file => downloads.push(file.suggestedFilename()));
  for (let attempt = 1; attempt <= 3; attempt++) {
    await download.press('Enter');
    await expect.poll(() => exports).toBe(attempt);
    await expect(download).toBeEnabled();
    await expect(page.getByRole('alert')).toContainText('No Excel file was downloaded.');
    await expect(page.getByText(/download started/)).toHaveCount(0);
    expect(downloads).toEqual([]);
  }
  const started = page.waitForEvent('download');
  await download.press('Enter');
  const file = await started;
  expect(file.suggestedFilename()).toBe('mukyakazze-operational-report.xlsx');
  expect(await readFile(await file.path())).toEqual(workbook);
  await expect(download).toBeFocused();
  await expect(page.getByRole('status')).toContainText('Excel report download started.');
  const from = page.getByLabel('From editorial date');
  const previous = await from.inputValue();
  await from.fill('2001-01-01');
  await expect(from).toBeFocused();
  const feedback = page.getByRole('status');
  await expect(feedback).toContainText('Run report to apply the changed dates.');
  await expect(feedback).toBeVisible();
  await expect(feedback).not.toHaveClass(/sr-only/);
  await expect(feedback).not.toContainText('download started');
  await expect(download).toBeDisabled();
  await from.fill(previous);
  await expect(download).toBeEnabled();
  await expect(feedback).toContainText('Report ready');
  await expect(feedback).not.toContainText('download started');
  const to = page.getByLabel('To editorial date');
  await to.fill('');
  await expect(download).toBeDisabled();
  await expect(feedback).toContainText('Run report to apply the changed dates.');
  await expect(to).toBeFocused();
  expect(requests).toBe(4);
  expect(exports).toBe(4);
});
