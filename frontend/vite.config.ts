import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwind from "@tailwindcss/vite";
export default defineConfig(({ mode }) => ({
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  plugins: [react(), tailwind()],
  build: {
    rollupOptions: {
      output: {
        manualChunks: {
          forms: ["zod", "react-hook-form", "@hookform/resolvers/zod"],
          framework: [
            "react",
            "react-dom",
            "react-router-dom",
            "@tanstack/react-query",
          ],
        },
      },
    },
  },
  server: {
    strictPort: true,
    proxy: {
      "/api":
        mode === "test" ? "http://127.0.0.1:8001" : "http://127.0.0.1:8000",
    },
  },
}));
