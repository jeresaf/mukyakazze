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
    await form.getByRole('button', {name: 'Save draft'}).click();
    await expect(draft.getByRole('heading', {name: `${title} · Draft`})).toBeVisible();
    await expect(draft.getByText('Actual start: 2026-12-05T01:00', {exact: false})).toBeVisible();

    const detail = draft.locator('section.panel').filter({
      has: draft.getByRole('heading', {name: `${title} · Draft`, exact: true}),
    });
    const recurrence = detail.getByRole('form', {name: 'Repeat event schedule', exact: true});
    await expect(recurrence).toHaveCount(1);
    const prepare = recurrence.getByRole('button', {name: 'Prepare dates', exact: true});
    await expect(prepare).toHaveCount(1);
    await prepare.click();
    await expect(recurrence.getByRole('textbox', {name: /Editorial dates/}))
      .toHaveValue('2026-12-11\n2026-12-18\n2026-12-25');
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
