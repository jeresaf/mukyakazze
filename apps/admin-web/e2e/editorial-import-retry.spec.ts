import {expect, test} from '@playwright/test';

test('failed draft import requires a fresh preview and confirmation', async ({page}) => {
  await page.route('**/api/v1/admin/auth/session/', route => route.fulfill({json: {
    user: {display_name: 'Synthetic editor', roles: ['Editor']},
    security: {mode: 'off', strong: false, stage: null},
    permissions: {view_issues: true, manage_issues: true},
  }}));
  await page.route('**/api/v1/admin/issues/*', route => route.fulfill({json: {count: 0, results: []}}));
  let previews = 0;
  const commits: string[] = [];
  await page.route('**/api/v1/admin/issues/workbook/', route => {
    const body = route.request().postDataBuffer()!.toString();
    if (body.includes('name="mode"\r\n\r\npreview')) {
      return route.fulfill({json: {
        token: 'review-' + ++previews, can_commit: true, issue_number: 12,
        week_start: '2026-12-24', roster: 0, teasers: 0, selections: [], checks: [],
      }});
    }
    commits.push(body.match(/review-\d+/)?.[0] ?? '');
    return route.fulfill({status: 409, json: {message: 'Issue changed.'}});
  });
  await page.goto('/');
  await page.getByRole('navigation', {name: 'Admin navigation'})
    .getByRole('button', {name: 'Weekly issues & picks'}).press('Enter');
  const file = page.getByLabel('Editorial workbook', {exact: true});
  await file.setInputFiles({name: 'draft.xlsx', mimeType: 'application/octet-stream', buffer: Buffer.from('sample')});
  const preview = page.getByRole('button', {name: 'Preview editorial workbook'});
  const confirm = page.getByRole('checkbox', {name: /I reviewed this workbook/});
  const commit = page.getByRole('button', {name: 'Commit editorial draft'});
  for (const attempt of [1, 2]) {
    await preview.press('Enter');
    await expect(confirm).toBeVisible();
    await expect(confirm).not.toBeChecked();
    await expect(commit).toBeDisabled();
    await expect(file).not.toHaveAccessibleDescription(/Issue changed/);
    await confirm.press('Space');
    await commit.press('Enter');
    await expect(page.getByRole('alert')).toContainText('Issue changed.');
    await expect(commit).toHaveCount(0);
    await expect(confirm).toHaveCount(0);
    await expect(file).toHaveAccessibleDescription(/Issue changed/);
    await expect(preview).toBeFocused();
    expect(commits).toHaveLength(attempt);
  }
  expect(commits).toEqual(['review-1', 'review-2']);
});
