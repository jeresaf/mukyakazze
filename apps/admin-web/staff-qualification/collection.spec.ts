import {randomUUID} from 'node:crypto';
import {expect, test, type Page} from '@playwright/test';
import {duplicateHtmlIds, openScreen, signIn} from './staff';
import {attachRecurrenceEvidence, observeRecurrence} from '../recurrence-qualification/trace';

const reason = 'Compared the synthetic venue and event listing';
const eventsPath = '/api/v1/admin/events/';
const repeatDates = ['2026-12-11', '2026-12-18', '2026-12-25'];
const nextDates = ['2026-12-12', '2026-12-19', '2026-12-26'];

type PersistedOccurrence = {
  id: string; event_id: string; version: number; status: string; editorial_date: string; starts_at: string; ends_at: string;
};

async function getOccurrence(page: Page, occurrenceId: string): Promise<PersistedOccurrence> {
  const response = await page.request.get(eventsPath + occurrenceId + '/');
  expect(response.status()).toBe(200);
  return response.json();
}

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
  const index = test.info().repeatEachIndex;
  const email = (role: string) => process.env.MUK_07ER_REPETITIONS === '1'
    ? `phase07er-${role}-${index}@example.test`
    : `phase07e-${role}@example.test`;
  const title = `Phase 07E synthetic overnight event ${randomUUID().slice(0, 8)}`;
  const collector = await browser.newContext({baseURL, viewport: {width: 390, height: 844}});
  const verifier = await browser.newContext({baseURL, viewport: {width: 1024, height: 800}});
  const draft = await collector.newPage();
  let releaseRepeatResponse: (() => void) | undefined;
  try {
    await observeRecurrence(draft);
    await signIn(draft, email('collector'));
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
    const {id: occurrenceId} = await response.json() as PersistedOccurrence;
    expect(occurrenceId).toMatch(/^[0-9a-f-]{36}$/);
    await expect(draft.getByRole('heading', {name: `${title} · Draft`})).toBeVisible();
    await expect(draft.getByText('Actual start: 2026-12-05T01:00', {exact: false})).toBeVisible();

    const detail = draft.locator('section.panel').filter({
      has: draft.getByRole('heading', {name: `${title} · Draft`, exact: true}),
    });
    const recurrence = detail.locator(`form[id="repeat-event-${occurrenceId}"]`);
    const prepare = recurrence.getByRole('button', {name: 'Prepare dates', exact: true});
    const dates = recurrence.locator('textarea[name="editorial_dates"]');
    const create = recurrence.getByRole('button', {name: 'Create repeat drafts', exact: true});
    const repeatPath = eventsPath + occurrenceId + '/repeat/';
    let repeatPosts = 0;
    draft.on('request', request => {
      if (request.method() === 'POST' && new URL(request.url()).pathname === repeatPath) repeatPosts++;
    });
    await detail.getByRole('button', {name: 'Add ticket tier', exact: true}).click();
    await detail.getByLabel('Tier name', {exact: true}).fill('Synthetic VIP');
    await detail.getByLabel('Amount (UGX)', {exact: true}).fill('25000');
    await detail.getByRole('button', {name: 'Save ticket tiers', exact: true}).click();
    await expect(draft.getByRole('status').filter({hasText: 'Ticket tiers saved.'})).toBeVisible();
    const source = await getOccurrence(draft, occurrenceId);

    await dates.fill('2026-02-30');
    await create.click();
    await expect(dates).toHaveAttribute('aria-invalid', 'true');
    await expect(dates).toHaveAccessibleDescription(/Enter 1–52 dates/);
    await dates.fill(repeatDates[0] + '\n' + repeatDates[0]);
    await create.click();
    await expect(recurrence.getByRole('alert')).toHaveText('Enter each repeat date once.');
    try {
      await expect(recurrence).toHaveCount(1);
      await expect(recurrence).toHaveAccessibleName('Repeat event schedule');
      await expect(prepare).toHaveCount(1);
      await expect(dates).toHaveAccessibleName('Editorial dates (YYYY-MM-DD, one per line)');
      await prepare.click();
      await expect(recurrence).toHaveCount(1);
      await expect(dates).toHaveCount(1);
      await expect(dates).toHaveValue(repeatDates.join('\n'));
      expect(await duplicateHtmlIds(draft)).toEqual([]);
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
    expect(repeatPosts).toBe(0);
    await create.click();
    const repeat = draft.getByRole('dialog', {name: 'Create repeat drafts?'});
    await expect(repeat).toHaveAccessibleDescription(/3 occurrences/);
    await expect(repeat.getByRole('button', {name: 'Cancel', exact: true})).toBeFocused();
    await draft.keyboard.press('Escape');
    await expect(repeat).toHaveCount(0);
    await expect(create).toBeFocused();
    expect(repeatPosts).toBe(0);
    expect((await getOccurrence(draft, occurrenceId)).version).toBe(source.version);

    const hold = new Promise<void>(resolve => { releaseRepeatResponse = resolve; });
    await draft.route('**' + repeatPath, async route => {
      // Relay the real, committed PostgreSQL response after exercising the busy state.
      const committed = await route.fetch();
      await hold;
      await route.fulfill({response: committed});
    });
    const repeated = draft.waitForResponse(result => result.request().method() === 'POST'
      && new URL(result.url()).pathname === repeatPath);
    await create.click();
    await repeat.getByRole('button', {name: 'Create drafts', exact: true}).click();
    await expect(create).toBeDisabled();
    await draft.keyboard.press('Enter');
    expect(repeatPosts).toBe(1);
    releaseRepeatResponse?.();
    const repeatedResponse = await repeated;
    expect(repeatedResponse.status()).toBe(201);
    const {source: updated, created_ids: ids} = await repeatedResponse.json() as {
      source: PersistedOccurrence; created_ids: string[];
    };
    expect(updated.id).toBe(source.id);
    expect(updated.version).toBe(source.version + 1);
    expect(ids).toHaveLength(3);
    expect(new Set([occurrenceId, ...ids]).size).toBe(4);
    await expect(draft.getByRole('status').filter({hasText: '3 repeat occurrences created as drafts.'})).toBeVisible();
    await expect(recurrence).toHaveCount(1);
    await expect(dates).toHaveValue('');
    for (const [i, id] of ids.entries()) {
      const record = await getOccurrence(draft, id);
      expect(record).toMatchObject({
        id, event_id: source.event_id, status: 'DRAFT', editorial_date: repeatDates[i],
        starts_at: nextDates[i] + 'T01:00:00+03:00', ends_at: nextDates[i] + 'T03:00:00+03:00',
      });
      const tiers = await draft.request.get(eventsPath + id + '/ticket-tiers/');
      expect(tiers.status()).toBe(200);
      expect((await tiers.json()).tiers).toEqual([
        expect.objectContaining({tier: 'Synthetic VIP', kind: 'PAID', amount_ugx: 25000}),
      ]);
    }
    const session = await draft.request.get('/api/v1/admin/auth/session/');
    const csrf = (await session.json()).csrf_token;
    const replay = await draft.request.post(repeatPath, {
      headers: {'X-CSRFToken': csrf},
      data: {expected_version: source.version, dates: repeatDates},
    });
    expect(replay.status()).toBe(409);
    expect((await getOccurrence(draft, occurrenceId)).version).toBe(updated.version);
    const matches = await draft.request.get(eventsPath, {params: {search: title}});
    expect(matches.status()).toBe(200);
    expect((await matches.json()).count).toBe(4);
    await action(draft, 'submit', false);
    await expect(draft.getByRole('heading', {name: `${title} · Submitted`})).toBeVisible();
    await expect(draft.getByRole('heading', {name: 'Workflow action'})).toHaveCount(0);

    const review = await verifier.newPage();
    await signIn(review, email('verifier'));
    await openScreen(review, 'Verification');
    const row = review.getByRole('row').filter({hasText: title});
    await row.getByRole('button', {name: 'View'}).click();
    await action(review, 'review');
    await expect(review.getByRole('heading', {name: `${title} · Under review`})).toBeVisible();
    await action(review, 'verify');
    await expect(review.getByRole('heading', {name: `${title} · Verified`})).toBeVisible();
    await expect(review.getByText('Evidence: Fixture evidence record')).toBeVisible();
  } finally {
    releaseRepeatResponse?.();
    await attachRecurrenceEvidence(draft, test.info());
    await Promise.allSettled([collector.close(), verifier.close()]);
  }
});
