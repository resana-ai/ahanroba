import { NextRequest, NextResponse } from "next/server";
import { afterEach, describe, expect, test } from "vitest";

import {
  clearTokens,
  cookieOptions,
  localizedNext,
  loginPath,
  safeNext,
  sameOrigin,
  writeTokens,
} from "./auth";
import { REFRESH_COOKIE, SESSION_COOKIE } from "./session-names";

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

describe("safeNext", () => {
  test.each([
    ["/talent?q=go", "/talent?q=go"],
    ["/fa/campaigns", "/fa/campaigns"],
    ["//evil.example/steal", "/"],
    ["/\\evil.example", "/"],
    ["/\t/evil.example", "/"],
    ["/\n/evil.example", "/"],
    ["/\r/evil.example", "/"],
    ["https://evil.example", "/"],
    ["javascript:alert(1)", "/"],
    ["", "/"],
    [null, "/"],
    [undefined, "/"],
  ])("%s becomes %s", (raw, expected) => {
    expect(safeNext(raw)).toBe(expected);
  });
});

describe("loginPath", () => {
  test("English is the unprefixed default", () => {
    expect(loginPath("en")).toBe("/login");
    expect(loginPath(undefined)).toBe("/login");
    expect(loginPath("en", "/talent?q=go lang")).toBe("/login?next=%2Ftalent%3Fq%3Dgo+lang");
  });

  test("Persian keeps its prefix and the encoded return path", () => {
    expect(loginPath("fa", "/fa/talent?q=go lang")).toBe(
      "/fa/login?next=%2Ffa%2Ftalent%3Fq%3Dgo+lang",
    );
  });
});

describe("sameOrigin", () => {
  const post = (headers: Record<string, string>) =>
    new NextRequest("https://ahanroba.resana.test/bff/org", { method: "POST", headers });

  test("accepts the public origin", () => {
    expect(sameOrigin(post({ origin: "https://ahanroba.resana.test" }))).toBe(true);
  });

  test("rejects any other origin", () => {
    expect(sameOrigin(post({ origin: "https://evil.example" }))).toBe(false);
    expect(sameOrigin(post({ origin: "http://ahanroba.resana.test" }))).toBe(false);
  });

  test("without an Origin header it trusts only non cross-site fetch metadata", () => {
    expect(sameOrigin(post({ "sec-fetch-site": "same-origin" }))).toBe(true);
    expect(sameOrigin(post({}))).toBe(true);
    expect(sameOrigin(post({ "sec-fetch-site": "cross-site" }))).toBe(false);
  });
});

describe("session cookies", () => {
  test("are httpOnly, lax and secure unless explicitly disabled", () => {
    expect(cookieOptions(60)).toEqual({
      httpOnly: true,
      sameSite: "lax",
      path: "/",
      secure: true,
      maxAge: 60,
    });
    setEnv("COOKIE_SECURE", "false");
    expect(cookieOptions(60).secure).toBe(false);
  });

  test("access cookie expires before the token, refresh cookie lasts thirty days", () => {
    const response = NextResponse.next();
    writeTokens(response, { access_token: "a1", refresh_token: "r1", expires_in: 900 });
    expect(response.cookies.get(SESSION_COOKIE)).toMatchObject({
      value: "a1",
      maxAge: 870,
      httpOnly: true,
    });
    expect(response.cookies.get(REFRESH_COOKIE)).toMatchObject({
      value: "r1",
      maxAge: 60 * 60 * 24 * 30,
    });
  });

  test("short-lived tokens still get a minute and missing refresh tokens are left alone", () => {
    const response = NextResponse.next();
    writeTokens(response, { access_token: "a2", expires_in: 10 });
    expect(response.cookies.get(SESSION_COOKIE)?.maxAge).toBe(60);
    expect(response.cookies.get(REFRESH_COOKIE)).toBeUndefined();
  });

  test("clearing removes both cookies", () => {
    const response = NextResponse.next();
    writeTokens(response, { access_token: "a3", refresh_token: "r3" });
    clearTokens(response);
    expect(response.cookies.get(SESSION_COOKIE)?.value ?? "").toBe("");
    expect(response.cookies.get(REFRESH_COOKIE)?.value ?? "").toBe("");
  });
});

describe("Post-login destination after a language change", () => {
  test("retains filters and fragments while replacing just the locale", () => {
    const path = "/campaigns?q=Support%20Lead&status=draft#details";
    expect(localizedNext(path, "fa")).toBe("/fa" + path);
    expect(localizedNext("/fa" + path, "en")).toBe(path);
    expect(localizedNext("/en" + path, "fa")).toBe("/fa" + path);
    expect(localizedNext("/factory", "fa")).toBe("/fa/factory");
    expect(localizedNext(null, "fa")).toBe("/fa");
  });

  test("keeps the destination on this site", () => {
    expect(safeNext("//own.invalid/path")).toBe("/");
    expect(localizedNext("/fa//own.invalid/path", "en")).toBe("/");
    expect(localizedNext("//outside.test/", "fa")).toBe("/fa");
  });
});
