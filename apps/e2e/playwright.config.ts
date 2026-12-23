import { defineConfig, devices } from '@playwright/test';

const baseURL = process.env.E2E_BASE_URL ?? 'http://localhost:4173';
const startServers = process.env.E2E_START_SERVERS === '1';

export default defineConfig({
  testDir: './tests',
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: [['list'], ['html', { open: 'never' }]],
  use: { baseURL, trace: 'retain-on-failure' },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  ...(startServers
    ? {
        webServer: [
          {
            command: 'node dist/main.js',
            cwd: '../api',
            url: 'http://127.0.0.1:3000/api/v1/health',
            reuseExistingServer: false,
            timeout: 60_000,
          },
          {
            command: 'pnpm exec vite preview --port 4173 --strictPort',
            cwd: '../web',
            url: baseURL,
            reuseExistingServer: false,
            timeout: 60_000,
          },
        ],
      }
    : {}),
});
