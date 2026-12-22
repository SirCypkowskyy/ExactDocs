import { defineConfig } from "@playwright/test";
import { STAGE } from "../videos/src/recording";
import screenshots from "./screenshots.config";

// `just videos-record` (videos.py) starts and seeds the server, then runs videos.ts.
export default defineConfig({
  ...screenshots,
  testMatch: "videos.ts",
  outputDir: "test-results/videos",
  use: { ...screenshots.use, viewport: STAGE, trace: "off", actionTimeout: 15_000 },
});
