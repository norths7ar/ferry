import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "VITE_");
  const target = env.VITE_API_PROXY || "http://127.0.0.1:18083";
  // Preserve the browser Host so backend same-origin writes also work in development.
  return { plugins: [react()], server: { proxy: { "/api": { target }, "/health": { target } } } };
});
