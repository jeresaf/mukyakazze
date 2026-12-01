import AxeBuilder from '@axe-core/playwright';
import {expect, test} from '@playwright/test';
import type {Session, User} from '../src/api';

const administrator: User = {
  id: 'administrator', email: 'admin@example.test', display_name: 'Admin fixture',
  is_active: true, roles: ['Administrator'], date_joined: '2026-01-01', session_version: 1,
};
const staff: User = {
  ...administrator, id: 'staff', email: 'collector@example.test', display_name: 'Collector fixture',
  roles: ['Collector'], session_version: 4,
};
const session: Pick<Session, 'user' | 'security'> & {permissions: Partial<Session['permissions']>} = {
  user: administrator,
  security: {mode: 'enroll', stage: null, strong: true, enrolled: true, step_up: true},
  permissions: {manage_accounts: true, view_audit: true},
};

test('workspace navigation, staff table, and session confirmation support keyboard use', async ({page}) => {
  const revocations: unknown[] = [];
  await page.route('**/api/v1/admin/auth/session/', route => route.fulfill({json: session}));
  await page.route('**/api/v1/admin/users/?page=1', route => route.fulfill({
    json: {count: 1, next: null, previous: null, results: [staff]},
  }));
  await page.route('**/api/v1/admin/users/staff/revoke/', route => {
    revocations.push(route.request().postDataJSON());
    return route.fulfill({status: 204});
  });

  await page.setViewportSize({width: 360, height: 800});
  await page.goto('/');
  await expect(page).toHaveTitle('Overview | MUKYAKAZZE');
  await page.keyboard.press('Tab');
  await expect(page.getByRole('link', {name: 'Skip to main content'})).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('main', {name: 'Overview'})).toBeFocused();

  await page.getByRole('button', {name: 'Menu', exact: true}).press('Enter');
  const navigation = page.getByRole('navigation', {name: 'Admin navigation'});
  await navigation.getByRole('button', {name: 'Users & roles'}).press('Enter');
  await expect(navigation).toBeHidden();
  await expect(page.getByRole('main', {name: 'Users & roles'})).toBeFocused();
  await expect(page).toHaveTitle('Users & roles | MUKYAKAZZE');

  const table = page.getByRole('region', {name: 'Staff accounts table'});
  await expect(table).toHaveAttribute('tabindex', '0');
  await table.press('ArrowRight');
  await expect.poll(() => table.evaluate(element => element.scrollLeft)).toBeGreaterThan(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
  expect((await new AxeBuilder({page}).analyze()).violations).toEqual([]);

  const revoke = page.getByRole('button', {name: 'Revoke sessions', exact: true});
  await revoke.press('Enter');
  const confirmation = page.getByRole('dialog', {name: 'Revoke staff sessions?'});
  await expect(confirmation).toHaveAccessibleDescription(`${staff.email} will need to sign in again on every device.`);
  await expect(confirmation.getByRole('button', {name: 'Cancel'})).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(confirmation.getByRole('button', {name: 'Revoke sessions'})).toBeFocused();
  expect((await new AxeBuilder({page}).analyze()).violations).toEqual([]);
  await page.keyboard.press('Escape');
  await expect(confirmation).toBeHidden();
  await expect(revoke).toBeFocused();
  expect(revocations).toEqual([]);

  await revoke.press('Enter');
  await confirmation.getByRole('button', {name: 'Revoke sessions'}).press('Enter');
  await expect(confirmation).toBeHidden();
  await expect.poll(() => revocations).toEqual([{expected_version: staff.session_version}]);
  await expect(revoke).toBeFocused();

  await page.setViewportSize({width: 1280, height: 800});
  await expect(table).toHaveCount(0);
  await expect(page.getByRole('table', {name: 'Staff accounts and actions'})).toBeVisible();
});
