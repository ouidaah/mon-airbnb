/// <reference types="vitest" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  // En développement, l'API locale répond sur le port 8000 ; les tests de bout en bout fixent API_URL
  server: { proxy: { "/api": process.env.API_URL ?? "http://127.0.0.1:8000" } },
  preview: { proxy: { "/api": process.env.API_URL ?? "http://127.0.0.1:8000" } },
  test: {
    environment: "jsdom", globals: true, setupFiles: ["./src/setupTests.ts"],
    include: ["src/**/*.test.{ts,tsx}"], // les parcours Playwright (e2e/) ne passent pas par vitest
  },
});
