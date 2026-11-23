import { defineConfig } from "@playwright/test";

const baseURL = process.env.E2E_BASE_URL || "http://localhost:3000";
const frontend = new URL(baseURL);
const loopback = frontend.hostname === "[::1]" ? "::1" : "127.0.0.1";

export default defineConfig({
  testDir: "./tests/e2e",
  fullyParallel: false,
  workers: 1,
  webServer:
    process.env.E2E_START_WEB === "1"
      ? {
          command: `npm run start -- --hostname ${loopback} --port ${frontend.port || "80"}`,
          url: baseURL,
          reuseExistingServer: false,
        }
      : undefined,
  timeout: 90000,
  expect: { timeout: 15000 },
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL,
    channel: "msedge",
    headless: true,
    viewport: { width: 1440, height: 1000 },
    screenshot: "only-on-failure",
    trace: "off",
  },
});
