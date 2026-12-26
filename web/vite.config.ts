import { defineConfig } from "vite";

// The screen is a static site. In development, API calls go to the local DisputeDesk API.
export default defineConfig({
  server: { port: 5173, proxy: { "/api": "http://127.0.0.1:8000" } },
  build: { outDir: "dist", sourcemap: true },
});
