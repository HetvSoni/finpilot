import path from "node:path";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The dev server proxies /api to the local FastAPI backend, so the browser sees a
// single origin and the httpOnly session cookie works without cross-site settings.
export default defineConfig({
  plugins: [react()],
  resolve: { alias: { "@": path.resolve(__dirname, "./src") } },
  server: {
    port: 5173,
    proxy: {
      "/api": { target: process.env.VITE_API_PROXY ?? "http://127.0.0.1:8000", changeOrigin: true },
    },
  },
  build: {
    // One bundle on purpose: hand-splitting React-dependent vendors into separate chunks broke module
    // load order in production (React internals undefined). ~320 kB gzipped is fine for this app.
    chunkSizeWarningLimit: 1200,
  },
  preview: {
    port: 4173,
    proxy: {
      "/api": { target: process.env.VITE_API_PROXY ?? "http://127.0.0.1:8000", changeOrigin: true },
    },
  },
});
