import { defineConfig } from '@playwright/test';

const directory = process.env.PUBLIC_WEB_TEST_DIR;
if (!directory) throw new Error('Run the suite with npm test after npm run build.');

const baseURL = 'http://127.0.0.1:3080';
export default defineConfig({
  testDir: './tests',
  workers: 1,
  forbidOnly: Boolean(process.env.CI),
  use: { baseURL, browserName: 'chromium', trace: 'retain-on-failure' },
  webServer: {
    command: 'node node_modules/next/dist/bin/next start -H 127.0.0.1 -p 3080',
    cwd: directory,
    env: { PUBLIC_WEB_MODE: 'synthetic', NEXT_TELEMETRY_DISABLED: '1' },
    url: `${baseURL}/api/public/v1/categories`,
    reuseExistingServer: false,
  },
});
