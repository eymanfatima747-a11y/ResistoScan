import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// During development the API runs on port 8000; Vite forwards /api calls to it.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { "/api": process.env.VITE_API_URL || "http://127.0.0.1:8000" },
  },
});
