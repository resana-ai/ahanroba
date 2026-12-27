import { NextRequest } from "next/server";
import { afterEach, expect, test, vi } from "vitest";

import { GET as callback } from "@/app/bff/auth/callback/route";
import { GET as login } from "@/app/bff/auth/login/route";
import { POST as logout } from "@/app/bff/auth/logout/route";
import { GET as refresh } from "@/app/bff/auth/refresh/route";

import proxy from "@/proxy";
import { PKCE_COOKIE, REFRESH_COOKIE, SESSION_COOKIE } from "./session-names";

const SITE = "https://ahanroba.resana.test";
afterEach(() => vi.unstubAllGlobals());

test("login shows a readable page while Core is down", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.reject(new TypeError("fetch failed"))),
  );
  const response = await login(new NextRequest(`${SITE}/bff/auth/login?locale=fa&next=/fa/talent`));
  expect(response.headers.get("location")).toBe(
    `${SITE}/fa/login?next=%2Ffa%2Ftalent&error=signin`,
  );
});

test.each([
  [503, false],
  [429, false],
  [400, true],
])("a refresh answered with %i signs out: %s", async (status, signedOut) => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response("{}", { status })),
  );
  const response = await refresh(
    new NextRequest(`${SITE}/bff/auth/refresh?next=/talent`, {
      headers: { cookie: `${REFRESH_COOKIE}=refresh-${status}` },
    }),
  );
  expect(response.headers.get("location")).toContain("/login?next=%2Ftalent");
  const cleared = response.headers.getSetCookie().some((c) => c.startsWith(`${REFRESH_COOKIE}=;`));
  expect(cleared).toBe(signedOut);
});

test.each([true, false])(
  "signing out ends the session here and at Core (Core up: %s)",
  async (up) => {
    const core = vi.fn<typeof fetch>(async () => {
      if (!up) throw new TypeError("fetch failed");
      return new Response(null);
    });
    vi.stubGlobal("fetch", core);
    const response = await logout(
      new NextRequest(`${SITE}/bff/auth/logout`, {
        method: "POST",
        headers: { cookie: `${SESSION_COOKIE}=a1; ${REFRESH_COOKIE}=r1` },
      }),
    );
    const [url, init] = core.mock.calls[0] ?? [];
    expect(url).toMatch(/\/oauth\/revoke$/);
    expect(new URLSearchParams(String(init?.body)).get("token")).toBe("r1");
    for (const name of [SESSION_COOKIE, REFRESH_COOKIE])
      expect(response.headers.getSetCookie().find((c) => c.startsWith(`${name}=;`))).toContain(
        "Path=/;",
      );
    expect(response.headers.get("location")).toContain("/oauth/logout?client_id=");
  },
);

test.each([
  ["next=%2Ffa%3Ftab%3Droles", "fa", "/fa?tab=roles"],
  ["locale=fa", "fa", "/fa"],
  ["locale=en&next=%2Ffa%2Ftalent%3Fq%3Drole%23new", "en", "/talent?q=role#new"],
  ["locale=fa&next=%2Ftalent%3Fq%3Drole", "fa", "/fa/talent?q=role"],
  ["next=%2Ffactory", "en", "/factory"],
] as const)("keeps the destination local for %s", async (query, locale, next) => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(null)),
  );
  const response = await login(new NextRequest(`${SITE}/bff/auth/login?${query}`));
  const authorize = new URL(response.headers.get("location") ?? "");
  expect(response.headers.get("Referrer-Policy")).toBe("no-referrer");
  expect(authorize.searchParams.get("ui_locales")).toBe(locale);
  expect(authorize.searchParams.has("lang")).toBe(false);
  expect(authorize.searchParams.has("next")).toBe(false);
  expect(JSON.parse(response.cookies.get(PKCE_COOKIE)?.value ?? "{}")).toMatchObject({
    next,
    locale,
  });
});

test("a Persian home filter survives an expired session without transport parameters", async () => {
  const response = proxy(new NextRequest(`${SITE}/fa?tab=roles&_rsc=transient`));
  const retry = new URL(response.headers.get("location") ?? "");
  expect(retry.pathname).toBe("/fa/login");
  expect(retry.searchParams.get("next")).toBe("/fa?tab=roles");
  const again = await refresh(new NextRequest(`${SITE}/bff/auth/refresh?next=%2Ffa%3Ftab%3Droles`));
  expect(again.headers.get("location")).toBe(`${SITE}/fa/login?next=%2Ffa%3Ftab%3Droles`);
});

test.each(["same", "different"])("cancelled sign-in with %s state", async (state) => {
  const next = "/fa/talent?q=one";
  const back = new NextRequest(`${SITE}/bff/auth/callback?state=${state}&error=access_denied`);
  back.cookies.set(
    PKCE_COOKIE,
    JSON.stringify({ next, locale: "fa", state: "same", verifier: "fixture" }),
  );
  const retry = new URL((await callback(back)).headers.get("location") ?? "");
  expect(retry.pathname).toBe("/fa/login");
  expect(retry.searchParams.get("error")).toBe("signin");
  expect(retry.searchParams.get("next")).toBe(state === "same" ? next : null);
});
