import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: '.',
  testMatch: 'magazine.spec.ts',
  workers: 1,
  timeout: 240_000,
  use: { browserName: 'chromium', headless: true },
});
