import { defineConfig } from '@playwright/test';

const composeURL = process.env.VERT_COMPOSE_BROWSER_URL;
if (composeURL && !/^http:\/\/(localhost|127\.0\.0\.1):\d+$/.test(composeURL)) {
  throw new Error('Use a loopback URL for the isolated Compose browser tests.');
}

export default defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  workers: 1,
  use: {
    baseURL: composeURL || 'http://127.0.0.1:5173',
    channel: process.env.PLAYWRIGHT_CHANNEL || 'msedge',
    trace: 'retain-on-failure',
  },
  webServer: composeURL ? undefined : {
    command: 'node node_modules/vite/bin/vite.js --host 127.0.0.1',
    url: 'http://127.0.0.1:5173',
    reuseExistingServer: !process.env.CI,
    timeout: 30000,
  },
});
