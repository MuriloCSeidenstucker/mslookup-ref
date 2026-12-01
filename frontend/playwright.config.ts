import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  expect: {
    timeout: 10_000,
  },
  fullyParallel: false,
  workers: 1,
  reporter: "list",
  use: {
    baseURL: "http://127.0.0.1:5174",
    trace: "on-first-retry",
  },
  webServer: [
    {
      command: "poetry run python frontend/e2e/e2e_backend.py",
      cwd: "..",
      url: "http://127.0.0.1:5011/medical-devices/metadata",
      reuseExistingServer: false,
      timeout: 30_000,
    },
    {
      command: "npx.cmd vite --port 5174 --host 127.0.0.1",
      cwd: ".",
      url: "http://127.0.0.1:5174",
      reuseExistingServer: false,
      timeout: 30_000,
      env: {
        VITE_API_BASE_URL: "http://127.0.0.1:5011",
      },
    },
  ],
  projects: [
    {
      name: "desktop-1366x768",
      use: { viewport: { width: 1366, height: 768 } },
    },
    {
      name: "desktop-1920x1080",
      use: { viewport: { width: 1920, height: 1080 } },
    },
  ],
});
