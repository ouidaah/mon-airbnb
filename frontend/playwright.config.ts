// Tests de bout en bout : vraie API (base dédiée), application compilée, Safari (WebKit) au format iPhone.
//   E2E_DATABASE_URL=… E2E_MOT_DE_PASSE=… npx playwright test
import { defineConfig, devices } from "@playwright/test";

const PYTHON = process.env.PYTHON ?? "python";
const API = "http://127.0.0.1:8011";

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  retries: process.env.CI ? 1 : 0,
  workers: 1, // une seule base partagée : les parcours s'enchaînent
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: { baseURL: "http://127.0.0.1:4173", trace: "retain-on-failure", screenshot: "only-on-failure" },
  projects: [{ name: "iPhone (WebKit)", use: { ...devices["iPhone 13"] } }],
  webServer: [
    {
      command: `"${PYTHON}" -m tests.preparer_e2e && "${PYTHON}" -m uvicorn app.main:app --host 127.0.0.1 --port 8011`,
      cwd: "../backend",
      url: `${API}/api/health`,
      timeout: 120_000,
      reuseExistingServer: false,
      env: {
        DATABASE_URL: process.env.E2E_DATABASE_URL ?? "",
        E2E_MOT_DE_PASSE: process.env.E2E_MOT_DE_PASSE ?? "",
        ENVIRONMENT: "development",
        DOCUMENTS_DIR: process.env.E2E_DOCUMENTS_DIR ?? "./data-e2e/documents",
      },
    },
    {
      command: "npx vite build && npx vite preview --host 127.0.0.1 --port 4173 --strictPort",
      url: "http://127.0.0.1:4173",
      timeout: 120_000,
      reuseExistingServer: false,
      env: { API_URL: API },
    },
  ],
});
