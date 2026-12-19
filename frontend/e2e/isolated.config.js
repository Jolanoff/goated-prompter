import { defineConfig } from "@playwright/test";

// The app skips its entry animations with reduced motion, so a page is measured as it stays, not half faded in.
export default defineConfig({
  testDir: ".",
  timeout: 30000,
  workers: 1,
  use: {
    baseURL: "http://127.0.0.1:5191",
    browserName: "chromium",
    contextOptions: { reducedMotion: "reduce" },
    channel: process.env.PLAYWRIGHT_CHANNEL,
    headless: true,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  webServer: [
    {
      command: "python ../tests/local_ui_server.py",
      env: { GOATED_UI_TEST_PORT: "8191" },
      cwd: "..",
      url: "http://127.0.0.1:8191/api/bootstrap",
      reuseExistingServer: false,
    },
    {
      command: "npm run dev -- --config e2e/vite.config.js",
      cwd: "..",
      url: "http://127.0.0.1:5191",
      reuseExistingServer: false,
    },
  ],
});
