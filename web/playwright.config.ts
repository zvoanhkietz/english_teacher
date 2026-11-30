import { fileURLToPath } from "node:url";
import { defineConfig } from "@playwright/test";

// E2E against the built UI served by the Python server on :8787.
// Default: fake engines (TUTOR_FAKE). E2E_REAL=1: an already running real server (`make start`
// or the dev-login variant) is reused instead.
const real = process.env.E2E_REAL === "1";
// Fake-engine runs use their own port so they never collide with a real `make start` on :8787.
const port = real ? 8787 : 8788;
const wav = fileURLToPath(new URL("./tests/e2e/fixtures/learner.wav", import.meta.url));

export default defineConfig({
  testDir: "tests/e2e",
  timeout: real ? 120_000 : 60_000,
  expect: { timeout: real ? 45_000 : 20_000 },
  retries: 0,
  use: {
    baseURL: `http://localhost:${port}`,
    channel: "chrome",
    trace: "retain-on-failure",
    launchOptions: {
      args: [
        "--use-fake-ui-for-media-stream",
        "--use-fake-device-for-media-stream",
        `--use-file-for-fake-audio-capture=${wav}%noloop`,
        "--autoplay-policy=no-user-gesture-required",
      ],
    },
  },
  webServer: real
    ? undefined
    : {
        command: `pnpm -s build && cd ../server && TUTOR_PORT=${port} uv run python ../scripts/serve_fake.py`,
        url: `http://127.0.0.1:${port}/health`,
        reuseExistingServer: false,
        timeout: 120_000,
      },
});
