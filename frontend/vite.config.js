import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development (npm run dev) the API calls are forwarded to the FastAPI backend on port 8000.
// In production the backend itself serves the built files at /ui.
const backend = "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  base: "/ui/",
  server: {
    port: 5173,
    proxy: { "/cases": backend, "/factchecks": backend, "/health": backend },
  },
});
