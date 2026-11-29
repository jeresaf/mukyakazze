import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './e2e',
  timeout: 90000,
  expect: {
    timeout: 30000
  },
  use: {
    baseURL: process.env.E2E_BASE_URL || 'http://localhost:8080'
  },
  workers: 1
});
