import {defineConfig} from '@playwright/test';

export default defineConfig({
  testDir:'./qualification',workers:1,retries:0,timeout:240_000,
  use:{baseURL:'http://localhost:8085',browserName:'chromium',acceptDownloads:true},
});
