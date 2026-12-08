import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: '.',
  testMatch: 'magazine.spec.ts',
  workers: 1,
  timeout: 360_000,
  use: { browserName: 'chromium', headless: true, actionTimeout: 10_000, navigationTimeout: 15_000 },
});
