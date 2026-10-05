import { defineConfig, devices } from '@playwright/test'

/**
 * End-to-end tests in a real browser against a real backend.
 *
 * By default Playwright starts its own servers: the API on a throwaway database
 * (scripts/e2e_server.py migrates and reseeds `twinlab_e2e_pw`, never the
 * development database) and a Vite dev server proxying to it.
 *
 *   npm run e2e         headless; trace and video kept only for failures
 *   npm run e2e:demo    slowed down, with a video of every test (the demo recording)
 *
 * E2E_BASE_URL runs the same tests against a stack that is already up (for example
 * `docker compose --profile app up`); E2E_PASSWORD must then be its SEED_PASSWORD.
 */
const API_PORT = Number(process.env.E2E_API_PORT ?? 8011)
const WEB_PORT = Number(process.env.E2E_WEB_PORT ?? 5181)
const PASSWORD = process.env.E2E_PASSWORD ?? 'e2e-demo-password'
const DEMO = Boolean(process.env.E2E_DEMO)
const EXTERNAL = process.env.E2E_BASE_URL

process.env.E2E_PASSWORD = PASSWORD // read by the tests (e2e/helpers.ts)

export default defineConfig({
  testDir: 'e2e',
  // One database for the whole run: tests go in order, one at a time.
  workers: 1,
  fullyParallel: false,
  retries: process.env.CI ? 1 : 0,
  forbidOnly: Boolean(process.env.CI),
  reporter: process.env.CI ? [['github'], ['html', { open: 'never' }]] : 'list',
  timeout: DEMO ? 180_000 : 60_000,
  expect: { timeout: 10_000 },
  use: {
    ...devices['Desktop Chrome'],
    baseURL: EXTERNAL ?? `http://localhost:${WEB_PORT}`,
    viewport: { width: 1440, height: 900 },
    locale: 'ru-RU',
    timezoneId: 'Asia/Almaty',
    trace: 'retain-on-failure',
    video: DEMO ? { mode: 'on', size: { width: 1440, height: 900 } } : 'retain-on-failure',
    launchOptions: { slowMo: DEMO ? 600 : 0 },
  },
  webServer: EXTERNAL
    ? undefined
    : [
        {
          command: 'uv run --directory ../backend python ../scripts/e2e_server.py',
          url: `http://localhost:${API_PORT}/api/health`,
          env: {
            E2E_API_PORT: String(API_PORT),
            E2E_PASSWORD: PASSWORD,
            E2E_DATABASE_URL:
              process.env.E2E_DATABASE_URL ??
              'postgresql+asyncpg://twinlab:twinlab@localhost:5433/twinlab_e2e_pw',
          },
          timeout: 180_000,
          reuseExistingServer: false,
        },
        {
          command: `npm run dev -- --port ${WEB_PORT} --strictPort`,
          url: `http://localhost:${WEB_PORT}`,
          env: { API_PROXY_TARGET: `http://localhost:${API_PORT}` },
          timeout: 60_000,
          reuseExistingServer: false,
        },
      ],
})
