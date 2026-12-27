import { defineConfig } from "@playwright/test"
export default defineConfig({
  testDir: "./tests",
  workers: 1,
  timeout: 45000,
  use: {
    baseURL: "http://127.0.0.1:1420",
    viewport: { width: 1440, height: 928 },
    launchOptions: {
      executablePath: process.env.CHROMIUM_PATH || "/usr/bin/chromium",
      args: ["--disable-dev-shm-usage"],
    },
  },
  webServer: {
    command: "EMPEIRIA_TEST=1 npm run dev",
    url: "http://127.0.0.1:1420",
    reuseExistingServer: false,
    timeout: 20000,
  },
})
