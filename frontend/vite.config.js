import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  test: {
    environment: "jsdom",
    env: { VITE_API_URL: "http://localhost:8000" },
    coverage: {
      include: ["src/**"],
      exclude: ["src/main.jsx", "src/firebase.js", "src/**/*.test.jsx"],
      thresholds: { lines: 75, functions: 75, statements: 75, branches: 75 },
    },
  },
});