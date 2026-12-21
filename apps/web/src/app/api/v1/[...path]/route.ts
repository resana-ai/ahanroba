import { validSegments } from "@/lib/route-segments";
import { type NextRequest, NextResponse } from "next/server";
import { hasLocale } from "next-intl";

import { type AppLocale, routing } from "@/i18n/routing";
import { clearTokens, sameOrigin, type Tokens, writeTokens } from "@/lib/auth";
import { refreshTokens } from "@/lib/oidc";
import { env } from "@/lib/env";
import { LOCALE_COOKIE, ORG_COOKIE, REFRESH_COOKIE, SESSION_COOKIE } from "@/lib/session-names";

const FORWARD_REQUEST = [
  "content-type",
  "accept",
  "idempotency-key",
  "if-match",
  "x-request-id",
  "last-event-id",
];
const FORWARD_RESPONSE = [
  "content-type",
  "content-disposition",
  "etag",
  "location",
  "retry-after",
  "ratelimit-limit",
  "ratelimit-remaining",
  "ratelimit-reset",
  "idempotent-replayed",
  "cache-control",
  "x-request-id",
];
const PROBLEM = "application/problem+json";

function uiLocale(request: NextRequest): AppLocale {
  const requested = request.headers.get("accept-language");
  if (hasLocale(routing.locales, requested)) return requested;
  const remembered = request.cookies.get(LOCALE_COOKIE)?.value;
  return hasLocale(routing.locales, remembered) ? remembered : routing.defaultLocale;
}

function problem(status: number, code: string, title: string) {
  return NextResponse.json(
    { type: `https://ahanroba.resana.ai/problems/${code}`, title, status, code },
    { status, headers: { "content-type": PROBLEM } },
  );
}

async function forward(request: NextRequest, { params }: { params: Promise<{ path: string[] }> }) {
  const { path } = await params;
  if (!validSegments(path)) return problem(404, "not-found", "Not found");
  const isPublic = path[0] === "public";
  const mutating = !["GET", "HEAD", "OPTIONS"].includes(request.method);
  if (mutating && !isPublic && !sameOrigin(request))
    return problem(403, "forbidden", "Cross-site request rejected");
  const target = new URL(`/v1/${path.map(encodeURIComponent).join("/")}`, env.apiInternalUrl);
  target.search = request.nextUrl.search;
  const headers = new Headers();
  for (const name of FORWARD_REQUEST) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  headers.set("accept-language", uiLocale(request));
  const forwarded = request.headers.get("x-forwarded-for");
  if (forwarded) headers.set("x-forwarded-for", forwarded);
  const body = mutating ? await request.arrayBuffer() : undefined;
  const send = (token: string | null) => {
    const outgoing = new Headers(headers);
    if (token) {
      outgoing.set("authorization", `Bearer ${token}`);
      const org = request.cookies.get(ORG_COOKIE)?.value;
      if (org) outgoing.set("x-resana-org", org);
    }
    return fetch(target, {
      method: request.method,
      headers: outgoing,
      body,
      cache: "no-store",
      redirect: "manual",
      signal: request.signal,
    });
  };
  const refresh = request.cookies.get(REFRESH_COOKIE)?.value;
  let token = isPublic ? null : (request.cookies.get(SESSION_COOKIE)?.value ?? null);
  let renewed: Tokens | null = null;
  if (!isPublic && !token && refresh) {
    renewed = await refreshTokens(refresh);
    token = renewed?.access_token ?? null;
  }
  if (!isPublic && !token) {
    const response = problem(401, "unauthenticated", "Authentication required");
    if (refresh) clearTokens(response);
    return response;
  }
  let upstream = await send(token);
  if (!isPublic && upstream.status === 401 && !renewed && refresh) {
    renewed = await refreshTokens(refresh);
    if (renewed) upstream = await send(renewed.access_token);
  }
  const out = new Headers();
  for (const name of FORWARD_RESPONSE) {
    const value = upstream.headers.get(name);
    if (value) out.set(name, value);
  }
  if (upstream.headers.get("content-type")?.startsWith("text/event-stream")) {
    out.set("cache-control", "no-cache, no-transform");
    out.set("x-accel-buffering", "no");
  }
  const response = new NextResponse(upstream.body, { status: upstream.status, headers: out });
  if (renewed) writeTokens(response, renewed);
  else if (!isPublic && upstream.status === 401 && refresh) clearTokens(response);
  return response;
}

export { forward as DELETE, forward as GET, forward as PATCH, forward as POST, forward as PUT };
