import { defineConfig } from "@playwright/test";
import { resolve } from "node:path";
const apps = [
  ["hermes", 4191],
  ["athena", 4192],
];
export default defineConfig({
  testDir: ".",
  testMatch: "*.spec.js",
  timeout: 30000,
  reporter: "list",
  workers: 2,
  use: {
    browserName: "chromium",
    serviceWorkers: "block",
    channel: process.env.PLAYWRIGHT_CHANNEL || undefined,
    launchOptions: { executablePath: process.env.PLAYWRIGHT_EXECUTABLE || undefined },
  },
  webServer: process.env.UI_LIVE_ONLY
    ? []
    : apps.map(([app, port]) => ({
        command: "node node_modules/vite/bin/vite.js preview --host 127.0.0.1 --strictPort --port " + port,
        cwd: resolve(import.meta.dirname, "../../apps/" + app + "/frontend"),
        url: "http://127.0.0.1:" + port,
        reuseExistingServer: false,
      })),
});
