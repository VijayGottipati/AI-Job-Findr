import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/upload-resume": { target: "http://127.0.0.1:8080", changeOrigin: true },
      "/upload-resume-pdf": { target: "http://127.0.0.1:8080", changeOrigin: true },
      "/find-jobs": { target: "http://127.0.0.1:8080", changeOrigin: true },
      "/status": { target: "http://127.0.0.1:8080", changeOrigin: true },
      "/health": { target: "http://127.0.0.1:8080", changeOrigin: true },
      "/openapi.json": { target: "http://127.0.0.1:8080", changeOrigin: true },
      "/docs": { target: "http://127.0.0.1:8080", changeOrigin: true },
    },
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
  },
});
