import {expect, type Page} from '@playwright/test';

export async function signIn(page: Page, email = process.env.E2E_EMAIL) {
  const password = process.env.E2E_PASSWORD;
  if (!email || !password) throw new Error('Set disposable staff qualification credentials.');
  await page.goto('/');
  await page.getByLabel('Email address').fill(email);
  await page.getByLabel('Password', {exact: true}).fill(password);
  await page.getByRole('button', {name: 'Sign in', exact: true}).press('Enter');
  await expect(page.getByRole('heading', {name: 'Overview', exact: true})).toBeVisible();
}

export async function openScreen(page: Page, name: string) {
  const menu = page.getByRole('button', {name: 'Menu', exact: true});
  if (await menu.isVisible()) await menu.click();
  await page.getByRole('navigation', {name: 'Admin navigation'})
    .getByRole('button', {name, exact: true}).click();
  await expect(page.getByRole('main', {name, exact: true})).toBeFocused();
}

export async function duplicateHtmlIds(page: Page) {
  return page.evaluate(() => {
    const seen = new Set<string>();
    const duplicates = new Set<string>();
    for (const node of document.querySelectorAll('[id]')) {
      if (seen.has(node.id)) duplicates.add(node.id);
      seen.add(node.id);
    }
    return [...duplicates];
  });
}
