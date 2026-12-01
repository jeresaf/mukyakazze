import {expect, test} from '@playwright/test';
import {duplicateHtmlIds, openScreen} from '../staff-qualification/staff';
import {attachRecurrenceEvidence, observeRecurrence} from './trace';

const occurrenceId = '66550101-0000-4000-8000-000000000001';
const title = 'Synthetic reconciliation fixture';
const occurrence = {
  id: occurrenceId, event_id: occurrenceId, version: 1, title, status: 'DRAFT',
  category_name: 'Music', venue_name: 'Fixture venue', editorial_date: '2026-12-04',
  starts_at: '2026-12-05T01:00:00+03:00', ends_at: '2026-12-05T03:00:00+03:00',
  poster_id: null, can_edit: true, can_repeat: true, is_cancelled: false, price_type: 'FREE',
};
const results = (rows: unknown[]) => ({results: rows, count: rows.length, previous: null, next: null});
const other = {...occurrence, id: '66550101-0000-4000-8000-000000000002', title: 'Other synthetic occurrence'};

test('a delayed history response leaves one recurrence form after the selected-event commit', async ({page}, info) => {
  await observeRecurrence(page);
  const warnings: string[] = [];
  page.on('console', message => {
    if (message.text().includes('Encountered two children with the same key')) warnings.push(message.text());
  });
  let releaseHistory!: () => void;
  const historyGate = new Promise<void>(resolve => { releaseHistory = resolve; });
  let releaseWrite!: () => void;
  const writeGate = new Promise<void>(resolve => { releaseWrite = resolve; });
  let observeSecondWrite!: () => void;
  const secondWrite = new Promise<void>(resolve => { observeSecondWrite = resolve; });
  let releaseOtherHistory!: () => void;
  const otherHistoryGate = new Promise<void>(resolve => { releaseOtherHistory = resolve; });
  let observeOtherHistory!: () => void;
  const pendingOtherHistory = new Promise<void>(resolve => { observeOtherHistory = resolve; });
  let version = 1;
  let otherHistory = 0;
  await page.route('**/api/v1/admin/**', async route => {
    const path = new URL(route.request().url()).pathname.replace('/api/v1/admin/', '');
    if (path === 'auth/session/') {
      await route.fulfill({json: {
        user: {id: 'synthetic', email: 'collector@example.test', roles: ['Collector']},
        security: {mode: 'off', stage: null},
        permissions: {view_events: true, create_events: true},
      }});
    } else if (path === 'events/statistics/') {
      await route.fulfill({json: {active: 1, cancelled: 0, by_status: {DRAFT: 1}}});
    } else if (path === 'events/') {
      await route.fulfill({json: results([{...occurrence, version}, other])});
    } else if (path.endsWith('/history/')) {
      const otherOccurrence = path.includes(other.id);
      if (otherOccurrence && ++otherHistory === 2) {
        observeOtherHistory();
        await otherHistoryGate;
      }
      if (!otherOccurrence) await historyGate;
      const delayedOther = otherOccurrence && otherHistory === 2;
      await route.fulfill({json: results([{
        id: 'fixture-history', action: 'return', version,
        reason: otherOccurrence ? delayedOther ? 'Stale other history' : 'Other history marker' : 'Delayed history marker',
        created_at: '2026-12-01T12:00:00+03:00',
      }])}).catch(error => { if (!delayedOther) throw error; });
    } else if (path.endsWith('/ticket-tiers/')) {
      if (route.request().method() === 'PUT') {
        if (version === 2) {
          observeSecondWrite();
          await writeGate;
          await route.fulfill({json: {...occurrence, version: 3}});
        } else {
          version++;
          await route.fulfill({json: {...occurrence, version}});
        }
      } else {
        await route.fulfill({json: {version: path.includes(other.id) ? 1 : version, tiers: []}});
      }
    } else if (path.endsWith('/assignments/')) {
      await route.fulfill({json: {version, collector_id: null, reviewer_id: null}});
    } else if (path.endsWith('/attachments/')) {
      await route.fulfill({json: {version, images: []}});
    } else {
      await route.fulfill({json: results([])});
    }
  });

  const forms = page.locator('form[id="repeat-event-' + occurrenceId + '"]');
  const otherForm = page.locator('form[id="repeat-event-' + other.id + '"]');
  const dates = forms.getByRole('textbox', {name: /Editorial dates/});
  const view = (name: string) => page.getByRole('row').filter({hasText: name}).getByRole('button', {name: 'View'});
  try {
    await page.goto('/');
    await expect(page.getByRole('heading', {name: 'Overview', exact: true})).toBeVisible();
    await openScreen(page, 'Events');
    await view(title).click();
    await expect(forms).toHaveCount(1);
    releaseHistory();
    await expect(page.getByText('Delayed history marker', {exact: true})).toBeVisible();
    await expect(forms).toHaveCount(1, {timeout: 1_000});
    await expect(forms).toHaveAccessibleName('Repeat event schedule');
    const labelledBy = await forms.getAttribute('aria-labelledby');
    if (!labelledBy) throw new Error('Missing recurrence heading binding');
    await dates.fill('2026-12-18');
    await page.getByRole('button', {name: 'Save ticket tiers', exact: true}).click();
    await expect(page.getByRole('status').filter({hasText: 'Ticket tiers saved.'})).toBeVisible();
    await expect(forms).toHaveAttribute('aria-labelledby', labelledBy);
    await expect(dates).toHaveValue('2026-12-18');

    await page.getByRole('button', {name: 'Save ticket tiers', exact: true}).click();
    await secondWrite;
    await view(other.title).click();
    await expect(otherForm.getByRole('textbox', {name: /Editorial dates/})).toHaveValue('');
    await expect(page.getByText('Other history marker', {exact: true})).toBeVisible();
    releaseWrite();
    await expect.poll(() => page.evaluate(() => {
      const records = (window as typeof window & {__mukRecurrenceEvidence?: {event: string}[]}).__mukRecurrenceEvidence ?? [];
      return records.some(record => record.event === 'ticket-write-ignored');
    })).toBe(true);
    await expect(forms).toHaveCount(0);

    await view(other.title).click();
    await pendingOtherHistory;
    await view(title).click();
    await expect(page.getByText('Delayed history marker', {exact: true})).toBeVisible();
    releaseOtherHistory();
    await expect(page.getByText('Stale other history', {exact: true})).toHaveCount(0);
    await expect(forms).toHaveCount(1);
    await expect(dates).toHaveValue('');
    await expect(otherForm).toHaveCount(0);
    expect(await duplicateHtmlIds(page)).toEqual([]);
    expect(warnings).toEqual([]);
  } finally {
    releaseHistory();
    releaseWrite();
    releaseOtherHistory();
    await attachRecurrenceEvidence(page, info);
    const dom = await forms.evaluateAll(nodes => nodes.map(node => ({
      id: node.id, labelledBy: node.getAttribute('aria-labelledby'), parent: node.parentElement?.tagName,
    })));
    await info.attach('reconciliation evidence', {
      body: JSON.stringify({warnings, forms: dom}), contentType: 'application/json',
    });
  }
});
