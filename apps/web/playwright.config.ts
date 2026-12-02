import { defineConfig } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";

const temporary = resolve("../../.tmp/playwright");
mkdirSync(temporary, { recursive: true });
process.env.TEMP = temporary;
process.env.TMP = temporary;

export default defineConfig({
  testDir: "./browser",
  timeout: 60000,
  workers: 1,
  outputDir: "../../data/processed/m1b/browser-artifacts",
  reporter: [["list"]],
  use: {
    baseURL: process.env.BIKE_WEB_TEST_URL ?? "http://127.0.0.1:8000",
    headless: true,

    viewport: { width: 412, height: 915 },
    hasTouch: true,
    isMobile: true,
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
  },
});
