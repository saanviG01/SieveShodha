import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "tests",
  workers: 1,
  timeout: 90000,
  expect: { timeout: 12000 },
  use: {
    baseURL: "http://localhost:5174",
    channel: "chrome",
    screenshot: "only-on-failure",
    viewport: { width: 1440, height: 900 },
  },
});
