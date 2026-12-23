import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// The browser only ever talks to :5173; /api is proxied to the API, so the session
// cookie is first-party and no CORS is needed.
const apiTarget = process.env.API_PROXY_TARGET ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "0.0.0.0",
    port: 5173,
    strictPort: true,
    proxy: { "/api": { target: apiTarget, changeOrigin: false } },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["src/testing/setup.ts"],
    // Playwright's browser tests are *.spec.ts under e2e/; Vitest runs only *.test.*.
    include: ["src/**/*.test.{ts,tsx}", "e2e/**/*.test.ts"],
    // The contrast test reads the stylesheet; Vitest empties CSS it does not process.
    css: { include: [/styles\.css/] },
  },
});
