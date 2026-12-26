import { afterEach, describe, expect, test } from "vitest";

import { env } from "./env";

const saved = { ...process.env };

/** Sets a real environment variable for one test; restored afterwards. */
const setEnv = (name: string, value: string) => {
  process.env[name] = value;
};

afterEach(() => {
  for (const name of Object.keys(process.env)) {
    if (!(name in saved)) delete process.env[name];
  }
  Object.assign(process.env, saved);
});

describe("env", () => {
  test("reads required settings lazily", () => {
    expect(env.publicUrl).toBe("https://ahanroba.resana.test");
    expect(env.oidcIssuer).toBe("https://core.resana.test");
    expect(env.oidcClientId).toBe("ahanroba-web");
    expect(env.apiInternalUrl).toBe("http://api.internal");
  });

  test("names the missing variable", () => {
    setEnv("API_INTERNAL_URL", "");
    expect(() => env.apiInternalUrl).toThrow(
      "Missing required environment variable API_INTERNAL_URL",
    );
  });

  test("talks to Core over the internal URL when one is set", () => {
    expect(env.oidcInternalUrl).toBe("https://core.resana.test");
    setEnv("OIDC_INTERNAL_URL", "http://core:8000");
    expect(env.oidcInternalUrl).toBe("http://core:8000");
  });

  test("cookies are secure by default", () => {
    expect(env.secureCookies).toBe(true);
    setEnv("COOKIE_SECURE", "false");
    expect(env.secureCookies).toBe(false);
  });
});
