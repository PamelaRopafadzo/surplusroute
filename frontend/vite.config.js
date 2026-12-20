import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development, Vite forwards API calls to the services running in Docker,
// so the browser only ever talks to one address (no CORS needed).
// In Docker, nginx does the same job (see nginx.conf).
export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    proxy: {
      "/api/health/auth": { target: "http://localhost:8001", rewrite: () => "/health" },
      "/api/health/inventory": { target: "http://localhost:8002", rewrite: () => "/health" },
      "/api/health/forecast": { target: "http://localhost:8003", rewrite: () => "/health" },
      "/api/health/donation": { target: "http://localhost:8004", rewrite: () => "/health" },
      "/api/health/notification": { target: "http://localhost:8005", rewrite: () => "/health" },
      "/api/health/matching": { target: "http://localhost:8006", rewrite: () => "/health" },
      "/api/health/routing": { target: "http://localhost:8007", rewrite: () => "/health" },
      "/api/auth": { target: "http://localhost:8001", rewrite: (p) => p.replace(/^\/api/, "") },
      "/api/admin": { target: "http://localhost:8001", rewrite: (p) => p.replace(/^\/api/, "") },
      "/api/products": { target: "http://localhost:8002", rewrite: (p) => p.replace(/^\/api/, "") },
      "/api/stock-events": { target: "http://localhost:8002", rewrite: (p) => p.replace(/^\/api/, "") },
      "/api/alerts": { target: "http://localhost:8003", rewrite: (p) => p.replace(/^\/api/, "") },
      "/api/forecasts": { target: "http://localhost:8003", rewrite: (p) => p.replace(/^\/api/, "") },
      "/api/charities": { target: "http://localhost:8006", rewrite: (p) => p.replace(/^\/api/, "") },
      "/api/travel-times": { target: "http://localhost:8007", rewrite: (p) => p.replace(/^\/api/, "") },
      "/api/routes": { target: "http://localhost:8007", rewrite: (p) => p.replace(/^\/api/, "") },
      "/api/offers": { target: "http://localhost:8004", rewrite: (p) => p.replace(/^\/api/, "") },
      "/ws": { target: "ws://localhost:8005", ws: true },
    },
  },
});
