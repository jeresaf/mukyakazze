import {randomUUID} from 'node:crypto';
import {expect, test, type Page} from '@playwright/test';
import {openScreen, signIn} from './staff';

const reason = 'Compared the synthetic venue and event listing';

async function action(page: Page, value: string, recordReason = true) {
  const form = page.locator('form').filter({has: page.getByRole('heading', {name: 'Workflow action'})});
  await form.getByLabel('Action', {exact: true}).selectOption(value);
  if (recordReason) await form.getByLabel('Reason', {exact: true}).fill(reason);
  if (value === 'verify') {
    await form.getByLabel('Verification method').fill('Synthetic source check');
    await form.getByLabel('Evidence / confirmation reference').fill('Fixture evidence record');
  }
  await form.getByRole('button', {name: 'Record action'}).click();
  await expect(page.getByRole('status').filter({hasText: 'Event action recorded.'})).toBeVisible();
}

test('collector submits an overnight event and a separate verifier verifies it', async ({browser, baseURL}) => {
  const title = `Phase 07E synthetic overnight event ${randomUUID().slice(0, 8)}`;
  const collector = await browser.newContext({baseURL, viewport: {width: 390, height: 844}});
  const verifier = await browser.newContext({baseURL, viewport: {width: 1024, height: 800}});
  try {
    const draft = await collector.newPage();
    await signIn(draft, 'phase07e-collector@example.test');
    await openScreen(draft, 'Events');
    await draft.getByRole('button', {name: 'New event', exact: true}).click();
    const form = draft.locator('form').filter({has: draft.getByRole('heading', {name: 'Register event draft'})});
    await form.getByLabel('Event name', {exact: true}).fill(title);
    const category = form.getByLabel('Category', {exact: true});
    await expect(category.locator('option')).not.toHaveCount(1);
    await category.selectOption({index: 1});
    await form.getByLabel('Venue', {exact: true}).selectOption({label: 'Phase 07E venue — Phase 07E area'});
    await form.getByLabel('Editorial date', {exact: true}).fill('2026-12-04');
    await form.getByLabel('Actual start date and time').fill('2026-12-05T01:00');
    await form.getByLabel('Actual end date and time').fill('2026-12-05T03:00');
    await form.getByLabel('Price type', {exact: true}).selectOption('FREE');
    await form.getByLabel('Source (official listing, call reference, etc.)').fill('Synthetic venue listing');
    const saved = draft.waitForResponse(response => response.request().method() === 'POST'
      && new URL(response.url()).pathname === '/api/v1/admin/events/');
    await form.getByRole('button', {name: 'Save draft'}).click();
    const response = await saved;
    expect(response.status()).toBe(201);
    const {id: occurrenceId} = await response.json() as {id: string};
    expect(occurrenceId).toMatch(/^[0-9a-f-]{36}$/);
    await expect(draft.getByRole('heading', {name: `${title} · Draft`})).toBeVisible();
    await expect(draft.getByText('Actual start: 2026-12-05T01:00', {exact: false})).toBeVisible();

    const detail = draft.locator('section.panel').filter({
      has: draft.getByRole('heading', {name: `${title} · Draft`, exact: true}),
    });
    const recurrence = detail.locator(`form[id="repeat-event-${occurrenceId}"]`);
    const prepare = recurrence.getByRole('button', {name: 'Prepare dates', exact: true});
    const dates = recurrence.locator('textarea[name="editorial_dates"]');
    try {
      await expect(recurrence).toHaveCount(1);
      await expect(recurrence).toHaveAccessibleName('Repeat event schedule');
      await expect(prepare).toHaveCount(1);
      await expect(dates).toHaveAccessibleName('Editorial dates (YYYY-MM-DD, one per line)');
      await prepare.click();
      await expect(recurrence).toHaveCount(1);
      await expect(dates).toHaveCount(1);
      await expect(dates).toHaveValue('2026-12-11\n2026-12-18\n2026-12-25');
    } catch (error) {
      const forms = await draft.locator('form[id^="repeat-event-"]').evaluateAll((nodes, currentId) =>
        nodes.map(node => ({
          currentOccurrence: node.id === 'repeat-event-' + currentId,
          labelled: node.hasAttribute('aria-labelledby'),
          dateFields: node.querySelectorAll('textarea').length,
          prepareControls: [...node.querySelectorAll('button')].filter(
            button => button.textContent?.trim() === 'Prepare dates',
          ).length,
        })), occurrenceId);
      await test.info().attach('recurrence diagnostics', {
        body: JSON.stringify(forms), contentType: 'application/json',
      });
      throw error;
    }
    await recurrence.getByRole('button', {name: 'Create repeat drafts', exact: true}).click();
    const repeat = draft.getByRole('dialog', {name: 'Create repeat drafts?'});
    await expect(repeat).toHaveAccessibleDescription(/3 occurrences/);
    await repeat.getByRole('button', {name: 'Create drafts', exact: true}).click();
    await expect(draft.getByRole('status').filter({hasText: '3 repeat occurrences created as drafts.'})).toBeVisible();
    await action(draft, 'submit', false);
    await expect(draft.getByRole('heading', {name: `${title} · Submitted`})).toBeVisible();
    await expect(draft.getByRole('heading', {name: 'Workflow action'})).toHaveCount(0);

    const review = await verifier.newPage();
    await signIn(review, 'phase07e-verifier@example.test');
    await openScreen(review, 'Verification');
    const row = review.getByRole('row').filter({hasText: title});
    await row.getByRole('button', {name: 'View'}).click();
    await action(review, 'review');
    await expect(review.getByRole('heading', {name: `${title} · Under review`})).toBeVisible();
    await action(review, 'verify');
    await expect(review.getByRole('heading', {name: `${title} · Verified`})).toBeVisible();
    await expect(review.getByText('Evidence: Fixture evidence record')).toBeVisible();
  } finally {
    await Promise.allSettled([collector.close(), verifier.close()]);
  }
});
