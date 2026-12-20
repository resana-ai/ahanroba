import { fileURLToPath } from "node:url";

import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

const here = (path: string) => fileURLToPath(new URL(path, import.meta.url));

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@/": here("./src/"),
      "server-only": here("./node_modules/server-only/empty.js"),
    },
  },
  test: {
    environment: "jsdom",
    server: { deps: { inline: ["next-intl"] } },
    setupFiles: ["./vitest.setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
    env: {
      PUBLIC_URL: "https://ahanroba.resana.test",
      OIDC_ISSUER: "https://core.resana.test",
      OIDC_CLIENT_ID: "ahanroba-web",
      API_INTERNAL_URL: "http://api.internal",
    },
    coverage: {
      provider: "v8",
      include: [
        "src/lib/auth.ts",
        "src/lib/debounce.ts",
        "src/lib/env.ts",
        "src/lib/files.ts",
        "src/lib/format.ts",
        "src/lib/hotkeys.ts",
        "src/components/page-header.tsx",
        "../../packages/ui/src/format.tsx",
      ],
      thresholds: { lines: 80, functions: 80, branches: 80, statements: 80 },
    },
  },
});
