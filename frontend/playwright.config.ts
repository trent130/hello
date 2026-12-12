import { defineConfig, devices } from "@playwright/test";
import { existsSync } from "node:fs";
import path from "node:path";

// Both servers are started by Playwright against throwaway state:
// - the Django API on a fresh SQLite file under /tmp (never the repo db.sqlite3),
// - the Next.js dev server on a separate port, proxying to that API.
// Ports are overridable because a dev machine may already use 8000/3100.
const apiPort = process.env.E2E_API_PORT ?? "8000";
const webPort = process.env.E2E_WEB_PORT ?? "3100";
const apiBaseUrl = `http://127.0.0.1:${apiPort}`;
const webBaseUrl = `http://127.0.0.1:${webPort}`;
const databasePath = process.env.E2E_DB ?? "/tmp/opencode/e2e.sqlite3";

const frontendDir = __dirname;
const repoRoot = path.resolve(frontendDir, "..");

const localPython = path.join(repoRoot, ".venv", "bin", "python");
const python =
  process.env.E2E_PYTHON ?? (existsSync(localPython) ? localPython : "python3");

export default defineConfig({
  testDir: "./e2e",
  outputDir: "test-results",
  fullyParallel: false,
  // One worker: the smoke tests share the seeded database and the favorite
  // toggle in one spec must not race another.
  workers: 1,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 2 : 0,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: webBaseUrl,
    trace: "on-first-retry",
    screenshot: "only-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: [
        `mkdir -p ${JSON.stringify(path.dirname(databasePath))}`,
        `${python} manage.py migrate --noinput`,
        `${python} scripts/seed_e2e.py`,
        `${python} manage.py runserver 127.0.0.1:${apiPort} --noreload`,
      ].join(" && "),
      cwd: repoRoot,
      url: `${apiBaseUrl}/health/`,
      reuseExistingServer: false,
      timeout: 180_000,
      env: {
        DJANGO_SETTINGS_MODULE: "main.settings",
        SECRET_KEY: "e2e-only",
        DEBUG: "True",
        DB_NAME: databasePath,
      },
    },
    {
      command: `npm run dev -- -p ${webPort}`,
      cwd: frontendDir,
      url: webBaseUrl,
      reuseExistingServer: false,
      timeout: 120_000,
      env: {
        NEXT_PUBLIC_API_BASE_URL: apiBaseUrl,
      },
    },
  ],
});
