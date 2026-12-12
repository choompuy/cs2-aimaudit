import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { fileURLToPath } from "node:url";

const repositoryRoot = fileURLToPath(new URL("..", import.meta.url));

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { fs: { allow: [repositoryRoot] }, proxy: { "/api": { target: "http://127.0.0.1:8765", changeOrigin: false } } },
  build: { sourcemap: false },
});
