import path from "node:path";
import { fileURLToPath } from "node:url";

import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const here = path.dirname(fileURLToPath(import.meta.url));

// In development the dashboard runs on :5173 and forwards API calls to the backend on :8000,
// so the browser sees one origin (no CORS setup needed). In production nginx does the same.
const backend = process.env.BACKEND_URL || "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      // The shared chat (also used by the website) is imported from its source, so a change
      // there shows up here without a separate build. React is pinned to the dashboard's own
      // copy so the chat and the dashboard never end up with two Reacts.
      "@helloq/chat": path.resolve(here, "../chat/src/index.js"),
      react: path.resolve(here, "node_modules/react"),
      "react-dom": path.resolve(here, "node_modules/react-dom"),
    },
    dedupe: ["react", "react-dom"],
  },
  server: {
    port: 5173,
    fs: { allow: [path.resolve(here, "..")] },
    proxy: {
      "/api": backend,
      "/health": backend,
      "/ready": backend,
    },
  },
  build: { outDir: "dist", sourcemap: false },
});
