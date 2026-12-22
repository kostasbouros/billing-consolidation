import { defineConfig, devices } from "@playwright/test";

// Browser tests (`npm run e2e`, `npm run e2e:scroll`). The acceptance test needs the docker compose
// stack on E2E_BASE_URL and ADMIN_EMAIL / ADMIN_PASSWORD in the environment; the scroll check needs
// only the web app, because it answers the API itself.
export default defineConfig({
  testDir: "e2e",
  testMatch: "**/*.spec.ts",
  timeout: 180_000,
  expect: { timeout: 15_000 },
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:5173",
    trace: "on-first-retry",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
