import { existsSync } from "node:fs";

import { defineConfig } from "@playwright/test";

// Browser tests against the built app (`npm run build` first) served by the API, with a
// fresh synthetic database. Run: npm run e2e
const DB = "/tmp/castrum-e2e.db";
const PORT = 8790;
// Cloud containers ship one Chromium at this path; elsewhere Playwright uses its own.
const CHROMIUM = "/opt/pw-browsers/chromium";

export default defineConfig({
  testDir: "e2e",
  fullyParallel: false,
  workers: 1,
  use: {
    baseURL: `http://127.0.0.1:${PORT}`,
    locale: "en-GB",
    launchOptions: existsSync(CHROMIUM) ? { executablePath: CHROMIUM } : {},
  },
  webServer: {
    command:
      `rm -f ${DB} /tmp/castrum-e2e_audit.db && ../.venv/bin/python e2e/seed.py ${DB} && ` +
      `CASTRUM_DB=${DB} CASTRUM_SECURE_COOKIES=0 ../.venv/bin/uvicorn api.main:app --app-dir .. --port ${PORT}`,
    url: `http://127.0.0.1:${PORT}/api/health`,
    reuseExistingServer: false,
    timeout: 60_000,
  },
});
