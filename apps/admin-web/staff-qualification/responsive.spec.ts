import AxeBuilder from '@axe-core/playwright';
import {expect, test, type Page} from '@playwright/test';
import {duplicateHtmlIds, openScreen, signIn} from './staff';

const widths = [360, 390, 768, 1024, 1280, 1440];
const screens = [
  'Overview', 'Events', 'Event calendar', 'Verification', 'Excel import & export', 'Reports & analytics',
  'Weekly issues & picks', 'Magazine publications', 'Media library', 'Categories', 'Locations',
  'Venues', 'Promoters', 'Sponsors', 'Users & roles', 'Audit log', 'Received editions',
];

async function fits(page: Page, width: number, name: string) {
  const documentWidth = await page.evaluate(() => document.documentElement.scrollWidth);
  expect.soft(documentWidth, `${name} at ${width}px`).toBeLessThanOrEqual(width);
}

async function scan(page: Page, screen: string) {
  const result = await new AxeBuilder({page}).analyze();
  const findings = result.violations.map(rule => ({
    id: rule.id, impact: rule.impact, targets: rule.nodes.map(node => node.target),
  }));
  const duplicateIds = await duplicateHtmlIds(page);
  await test.info().attach(`axe ${screen}`, {
    body: JSON.stringify({screen, checksPassed: result.passes.length, review: result.incomplete.map(rule => rule.id), findings, duplicateIds}),
    contentType: 'application/json',
  });
  expect.soft(findings, screen).toEqual([]);
  expect.soft(duplicateIds, screen + ' duplicate IDs').toEqual([]);
}

test('real admin screens expose focused navigation and reflow at six widths', async ({page}) => {
  await page.setViewportSize({width: 360, height: 800});
  await page.goto('/');
  await expect(page.getByRole('heading', {name: 'Welcome back'})).toBeVisible();
  await scan(page, 'Sign in');
  await signIn(page);

  for (const width of widths) {
    await page.setViewportSize({width, height: 800});
    await expect(page.getByRole('button', {name: 'Menu', exact: true}))[width < 901 ? 'toBeVisible' : 'toBeHidden']();
    await fits(page, width, 'Overview');
  }
  await page.setViewportSize({width: 360, height: 800});
  for (const screen of screens) {
    await openScreen(page, screen);
    await expect(page.getByRole('main').getByRole('heading', {level: 1})).toBeVisible();
    await expect(page).toHaveTitle(`${screen} | MUKYAKAZZE`);
    await expect(page.getByRole('status').filter({hasText: /^Loading/})).toHaveCount(0);
    await fits(page, 360, screen);
    await scan(page, screen);
  }

  await openScreen(page, 'Events');
  await page.getByRole('button', {name: 'New event', exact: true}).click();
  await expect(page.getByRole('heading', {name: 'Register event draft'})).toBeVisible();
  await scan(page, 'Register event draft');
  for (const width of [320, ...widths]) {
    await page.setViewportSize({width, height: 800});
    await fits(page, width, 'Register event draft');
  }
});
