import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: '.',
  testMatch: 'integrated.spec.ts',
  workers: 1,
  timeout: 150_000,
  use: { browserName: 'chromium', headless: true },
});
