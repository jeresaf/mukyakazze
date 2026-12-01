import {defineConfig} from '@playwright/test';

export default defineConfig({
  testDir: './recurrence-qualification',
  workers: 1,
  retries: 0,
  timeout: 45_000,
  outputDir: './test-results/phase07er',
  reporter: [['list'], ['json', {outputFile: './test-results/phase07er-reconciliation.json'}]],
  use: {
    baseURL: process.env.E2E_BASE_URL || 'http://localhost:8080',
    browserName: 'chromium',
  },
});
