import { defineConfig } from '@playwright/test';

/** A desk of its own, seeded afresh, beside the one that may be running on port 8150. */
const PORT = 8151;

export default defineConfig({
  testDir: 'tests/browser',
  outputDir: 'test-results',
  // One database serves all checks, so they run one after the other.
  workers: 1,
  forbidOnly: Boolean(process.env.CI),
  reporter: 'list',
  use: {
    baseURL: `http://127.0.0.1:${PORT}`,
    channel: 'chrome',
    viewport: { width: 1512, height: 690 },
    trace: 'retain-on-failure',
  },
  webServer: {
    command: `uv run silt-fence seed --reset && uv run silt-fence serve --port ${PORT}`,
    cwd: '..',
    env: {
      SILT_FENCE_DATA_DIR: 'var/browser-checks',
      SILT_FENCE_OFFLINE: '1',
      SILT_FENCE_OFFICE_PASSWORD: 'hold-the-line',
    },
    url: `http://127.0.0.1:${PORT}/sign-in`,
    timeout: 120_000,
    reuseExistingServer: false,
  },
});
