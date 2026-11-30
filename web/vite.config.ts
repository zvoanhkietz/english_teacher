import { defineConfig } from "vitest/config";

const SERVER = "http://127.0.0.1:8787";

export default defineConfig({
  server: {
    host: "localhost",
    port: 5173,
    strictPort: true, // mic permission is per origin incl. port: keep it fixed
    proxy: {
      "/ws": { target: SERVER.replace("http", "ws"), ws: true },
      "/token": SERVER,
      "/api": SERVER,
      "/health": SERVER,
    },
  },
  build: { target: "es2022" },
  test: {
    environment: "jsdom",
    include: ["tests/unit/**/*.test.ts"],
    coverage: {
      provider: "v8",
      include: ["src/**/*.ts"],
      // browser-only adapters (mic/VAD, WebAudio output, bootstrap) are covered by e2e
      exclude: [
        "src/main.ts",
        "src/audio/mic-vad.ts",
        "src/audio/pcm-player.ts",
        "src/avatar/live2d-avatar.ts",
        "src/avatar/speech-lips.ts",
        "src/camera/camera.ts",
        "src/audio/denoise.ts",
      ],
      thresholds: { lines: 80, functions: 80, statements: 80, branches: 75 },
    },
  },
});
