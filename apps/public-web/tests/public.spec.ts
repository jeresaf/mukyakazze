import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import { readFile, rename, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import { categoriesResponseSchema, detailSchema, eventResponseSchema, filtersSchema, listSchema } from '../lib/contract';
import { kampalaDate } from '../lib/dates';
import fixture from '../fixtures/v1/public.json';
import negative from './fixtures/negative.json';

const month = 'from=2026-12-01&to=2027-01-01';
const events = '/api/public/v1/events';

test('homepage navigation, search and static pages', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Good things going on.');
  await page.getByRole('searchbox', { name: 'Search events' }).fill('Studio');
  await page.getByRole('button', { name: 'Search', exact: true }).click();
  await expect(page).toHaveURL(/\/events\?q=Studio$/);
  await page.getByRole('navigation', { name: 'Main', exact: true }).getByRole('link', { name: 'About' }).click();
  await expect(page.getByText('Placeholder organizational copy')).toBeVisible();
  await page.getByRole('navigation', { name: 'Footer' }).getByRole('link', { name: 'Contact' }).click();
  await expect(page.locator('a[href^="mailto:"], a[href^="tel:"]')).toHaveCount(0);
});

test('filters, pagination, reload and browser history', async ({ page }) => {
  await page.goto(`/events?${month}&limit=2`);
  await expect(page.getByRole('status').filter({ hasText: '10 events found' })).toBeVisible();
  await page.getByRole('link', { name: 'Next', exact: true }).click();
  await expect(page).toHaveURL(/page=2/);
  await expect(page.getByText('Page 2 of 5')).toBeVisible();
  await page.reload();
  await expect(page.getByText('Page 2 of 5')).toBeVisible();
  await page.goBack();
  await expect(page.getByText('Page 1 of 5')).toBeVisible();
  await page.getByLabel('Category').selectOption('music');
  await page.getByRole('searchbox').fill('vinyl');
  await page.getByRole('button', { name: 'Apply filters' }).click();
  await expect(page.getByRole('status').filter({ hasText: '1 event found' })).toBeVisible();
  await page.getByRole('link', { name: 'After Hours Vinyl', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('After Hours Vinyl');
  await expect(page.locator('time')).toHaveText(/15 Dec 2026.*16 Dec 2026.*EAT/);
  await expect(page.getByText('UGX 40,000')).toBeVisible();
  await page.goBack();
  await expect(page.getByLabel('Category')).toHaveValue('music');
  await expect(page.getByRole('searchbox')).toHaveValue('vinyl');
});

test('prices, empty results and generic invalid filters', async ({ page }) => {
  await page.goto('/events/paper-lantern-studio-session');
  await expect(page.getByText('Free', { exact: true })).toBeVisible();
  await page.goto('/events/matinee-short-films');
  await expect(page.getByText('Price unavailable')).toBeVisible();
  await page.goto(`/events?${month}&q=zzzzzzz`);
  await expect(page.getByRole('heading', { name: 'No matching events' })).toBeVisible();
  for (const query of ['page=99999', 'q=a&q=b', 'limit=51', 'category=oops', 'from=2026-02-30',
    'to=2026-12-01', 'from=2026-12-02&to=2026-12-01', 'from=2026-01-01&to=2026-03-01', 'unexpected=1']) {
    expect((await page.goto(`/events?${query}`))?.status()).toBe(400);
    await expect(page.getByRole('heading', { name: 'Those filters are invalid' })).toBeVisible();
  }
});

test('calendar uses Kampala start dates and links to details', async ({ page }) => {
  expect(kampalaDate('2026-12-15T22:00:00Z')).toBe('2026-12-16');
  await page.goto('/calendar?month=2026-12');
  await expect(page.getByRole('heading', { name: 'Tuesday, 15 December' })).toBeVisible();
  await expect(page.getByRole('link', { name: '1 event on Tuesday, 15 December' })).toHaveAttribute('href', '#day-2026-12-15');
  await page.getByRole('link', { name: 'Next month' }).click();
  await expect(page.getByRole('heading', { name: 'January 2027' })).toBeVisible();
  await expect(page.getByText('No events this month.', { exact: false })).toBeVisible();
  await page.getByRole('link', { name: 'Previous month' }).click();
  await page.getByLabel('Category').selectOption('music');
  await page.getByRole('searchbox').fill('vinyl');
  await page.getByRole('button', { name: 'Apply filters' }).click();
  const agenda = page.getByRole('region', { name: 'Agenda' });
  await expect(agenda.getByRole('link')).toHaveText(['After Hours Vinyl']);
  await page.getByRole('link', { name: 'Next month' }).click();
  await expect(page.getByLabel('Category')).toHaveValue('music');
  await expect(page.getByText('No matching events this month.', { exact: false })).toBeVisible();
});

test('versioned GET and HEAD contract, bounded filters and safe summaries', async ({ request }) => {
  const categories = await request.get('/api/public/v1/categories');
  expect(categoriesResponseSchema.parse(await categories.json()).categories).toHaveLength(4);
  const list = await request.get(`${events}?${month}&limit=2`);
  expect(listSchema.parse(await list.json()).pagination).toEqual({ page: 1, limit: 2, total: 10, pages: 5 });
  expect((await list.json()).events[0]).not.toHaveProperty('description');
  const date = await request.get(`${events}?from=2026-12-15&to=2026-12-16`);
  expect((await date.json()).events.map((event: { slug: string }) => event.slug)).toEqual(['after-hours-vinyl']);
  const search = await request.get(`${events}?${month}&q=fold%20paper`);
  expect((await search.json()).events).toHaveLength(1);
  const detail = await request.get(`${events}/after-hours-vinyl`);
  expect(eventResponseSchema.parse(await detail.json()).event.price.amount).toBe(40000);
  const head = await request.head(events);
  expect(head.status()).toBe(200);
  expect(await head.text()).toBe('');
  expect((await request.post(events)).headers().allow).toBe('GET, HEAD');
  expect((await request.get(`${events}?q=${'a'.repeat(101)}`)).status()).toBe(400);
  expect((await request.get(`${events}?page=1&page=1`)).status()).toBe(400);
  expect((await request.get(`${events}?resource=events`)).status()).toBe(400);
  expect(filtersSchema.safeParse({ extra: true }).success).toBe(false);
});

test('inactive records, nested fields, metadata, robots and sitemap', async ({ request, page }) => {
  expect(detailSchema.safeParse({ ...fixture.events[0], venue: {
    ...fixture.events[0].venue, ...negative.nestedVenueField,
  } }).success).toBe(false);
  for (const inactive of negative.inactive) {
    const json = await request.get(`${events}/${inactive.slug}`);
    expect(json.status()).toBe(404);
    expect(await json.json()).toEqual({ version: 1, error: 'not_found' });
    expect((await page.goto(`/events/${inactive.slug}`))?.status()).toBe(404);
    await expect(page).toHaveTitle('Page unavailable | MUKYAKAZZE');
    expect(await page.content()).not.toContain(inactive.title);
  }
  for (const url of ['/', `/events?${month}`, '/events/after-hours-vinyl', '/calendar?month=2026-12',
    '/sitemap.xml', `${events}?${month}`, `${events}?q=CANARY&${month}`]) {
    const response = await request.get(url);
    expect(response.headers()['x-robots-tag']).toContain('noindex, nofollow');
    expect(response.headers()['cache-control']).toContain('no-store');
    if (url === '/sitemap.xml') expect(response.status()).toBe(404);
    const body = await response.text();
    for (const record of negative.inactive) expect(body).not.toContain(record.title);
    expect(body).not.toContain(negative.nestedVenueField.internalContact);
  }
  expect(await (await request.get('/robots.txt')).text()).toContain('Disallow: /');
});

test('missing and contaminated disposable fixtures return 503 on HTML and JSON', async ({ request }) => {
  const path = join(process.env.PUBLIC_WEB_TEST_DIR!, 'fixtures/v1/public.json');
  const original = await readFile(path, 'utf8');
  const assertUnavailable = async () => {
    for (const url of ['/', '/events/after-hours-vinyl', '/calendar']) {
      const response = await request.get(url);
      expect(response.status()).toBe(503);
      expect(await response.text()).not.toMatch(/CANARY_|After Hours Vinyl/);
    }
    const json = await request.get(events);
    expect(json.status()).toBe(503);
    expect(await json.json()).toEqual({ version: 1, error: 'unavailable' });
  };
  await rename(path, `${path}.original`);
  try {
    await assertUnavailable();
    for (const inactive of negative.inactive) {
      await writeFile(path, JSON.stringify({ ...fixture, events: [...fixture.events, inactive] }));
      await assertUnavailable();
    }
    const contaminated = { ...fixture.events[0], venue: { ...fixture.events[0].venue, ...negative.nestedVenueField } };
    await writeFile(path, JSON.stringify({ ...fixture, events: [contaminated, ...fixture.events.slice(1)] }));
    await assertUnavailable();
    expect(original).not.toContain('CANARY_');
  } finally {
    await rename(`${path}.original`, path);
  }
  expect((await request.get(events)).status()).toBe(200);
});

for (const width of [320, 360, 390, 768, 1024, 1440]) {
  test(`responsive navigation, keyboard and reflow at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await page.goto('/');
    await page.keyboard.press('Tab');
    await expect(page.getByRole('link', { name: 'Skip to content' })).toBeFocused();
    await page.keyboard.press('Enter');
    await expect(page.locator('main')).toBeFocused();
    if (width <= 672) {
      const menu = page.locator('summary').filter({ hasText: 'Menu' });
      await menu.focus();
      await page.keyboard.press('Enter');
      await expect(page.getByRole('navigation', { name: 'Main', exact: true })).toBeVisible();
      await page.keyboard.press('Escape');
      await expect(menu).toBeFocused();
      await expect(page.getByRole('navigation', { name: 'Main', exact: true })).toBeHidden();
    } else {
      await expect(page.getByRole('navigation', { name: 'Main', exact: true })).toBeVisible();
    }
    for (const path of ['/', `/events?${month}`, '/calendar?month=2026-12', '/events/matinee-short-films']) {
      await page.goto(path);
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
      if (path.startsWith('/calendar')) {
        await expect(page.getByRole('heading', { name: 'Agenda', exact: true })).toBeVisible();
        expect(await page.getByRole('table').count()).toBe(width >= 768 ? 1 : 0);
      }
      if (width === 320 || width === 1440) {
        const audit = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze();
        expect(audit.violations.map(({ id, nodes }) => ({ id, targets: nodes.map(node => node.target) }))).toEqual([]);
      }
    }
  });
}
