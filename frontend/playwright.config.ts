import { defineConfig } from "@playwright/test";
const baseURL = "http://127.0.0.1:3091";
export default defineConfig({
  testDir: "./tests",
  reporter: process.env.CI
    ? [["list"], ["junit", { outputFile: "test-results/playwright.xml" }]]
    : "list",
  use: {
    baseURL,
    launchOptions: {
      executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH,
    },
  },
  webServer: {
    command: "node .next/standalone/server.js",
    url: baseURL,
    env: { PORT: "3091", HOSTNAME: "127.0.0.1" },
  },
  workers: 1,
  expect: { timeout: 8000 },
});
