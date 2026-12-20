import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig, devices } from "@playwright/test";

const PORT = 8503;
const python =
  process.env.PYTHON ?? (process.platform === "win32" ? ".venv\\Scripts\\python.exe" : ".venv/bin/python");

// One backend in demo mode with a fresh SQLite file per run. Specs share it, so they run in file order.
// A file, not an in-memory DB: in-memory SQLite shares one connection between requests, and concurrent
// requests then commit or roll back each other's transactions.
const db = join(tmpdir(), `traderz-e2e-${process.pid}-${Date.now()}.db`).replace(/\\/g, "/");
export default defineConfig({
  testDir: "e2e",
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: `http://127.0.0.1:${PORT}`,
    // Non-UTC zone so tests catch times rendered in UTC instead of the viewer's local time.
    timezoneId: "Europe/Berlin",
    locale: "en-US",
    // Skip the first-run tour; the tour spec clears this to test it.
    storageState: {
      cookies: [],
      origins: [{ origin: `http://127.0.0.1:${PORT}`, localStorage: [{ name: "traderz.tourDone", value: "1" }] }],
    },
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], channel: process.env.PW_CHANNEL } }],
  webServer: {
    command: `${python} -m uvicorn app.main:app --host 127.0.0.1 --port ${PORT}`,
    cwd: "../backend",
    url: `http://127.0.0.1:${PORT}/api/health`,
    reuseExistingServer: false,
    timeout: 60_000,
    env: {
      DATA_MODE: "demo",
      DEMO_NOW: "2026-12-15T15:30:00Z",
      DATABASE_URL: `sqlite:///${db}`,
      FRONTEND_DIST: "../frontend/dist",
      SCHEDULER_ENABLED: "false",
      WEBHOOK_SECRET: "e2e-secret",
      ALPACA_API_KEY: "",
      ALPACA_SECRET_KEY: "",
      AUDIT_PROVIDER: "simulated",
      OPENAI_API_KEY: "",
      ANTHROPIC_API_KEY: "",
      TELEGRAM_BOT_TOKEN: "",
      LOCAL_LLM_ENABLED: "false",
    },
  },
});
