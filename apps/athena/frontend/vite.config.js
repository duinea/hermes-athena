import { defineConfig } from "vite";
export default defineConfig({
  resolve: { dedupe: ["react", "react-dom", "keycloak-js"] },
  esbuild: { jsx: "automatic" },
  server: { fs: { allow: [".", "../../../packages/ui"] }, proxy: { "/api": "http://127.0.0.1:8102" } },
});
