import {defineConfig, type BrowserName} from '@playwright/test';

const browsers: BrowserName[] = ['chromium', 'firefox', 'webkit'];

export default defineConfig({
  testDir: './staff-qualification',
  workers: 1,
  retries: 0,
  timeout: 180_000,
  expect: {timeout: 15_000},
  outputDir: './test-results/phase07e',
  reporter: [['list'], ['./staff-qualification/evidence.ts']],
  projects: browsers.map(browserName => ({
    name: browserName,
    testMatch: browserName === 'chromium' ? '**/*.spec.ts' : '**/responsive.spec.ts',
    use: {browserName},
  })),
  use: {
    baseURL: process.env.E2E_BASE_URL || 'http://localhost:8080',
    actionTimeout: 15_000,
    trace: 'off',
    screenshot: 'off',
    video: 'off',
  },
});
