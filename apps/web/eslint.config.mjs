import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

const config = [
  ...nextVitals,
  ...nextTs,
  {
    ignores: [
      ".next/**",
      "playwright-report/**",
      "test-results/**",
      "coverage/**",
      "src/lib/api/schema.d.ts",
      "next-env.d.ts",
    ],
  },
  {
    rules: {
      "@typescript-eslint/consistent-type-imports": "error",
      "react/jsx-no-useless-fragment": "error",
    },
  },
];

export default config;
