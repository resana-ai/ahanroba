import "server-only";

import type { NextRequest, NextResponse } from "next/server";

import { env } from "./env";
import { REFRESH_COOKIE, SESSION_COOKIE } from "./session-names";

export type Tokens = {
  access_token: string;
  refresh_token?: string;
  expires_in?: number;
  scope?: string;
};

const REFRESH_MAX_AGE = 60 * 60 * 24 * 30;
const SKEW_S = 30;

export function cookieOptions(maxAge: number) {
  return { httpOnly: true, sameSite: "lax" as const, path: "/", secure: env.secureCookies, maxAge };
}

export function writeTokens(response: NextResponse, tokens: Tokens): void {
  const ttl = Math.max(60, (tokens.expires_in ?? 900) - SKEW_S);
  response.cookies.set(SESSION_COOKIE, tokens.access_token, cookieOptions(ttl));
  if (tokens.refresh_token)
    response.cookies.set(REFRESH_COOKIE, tokens.refresh_token, cookieOptions(REFRESH_MAX_AGE));
}

export function clearTokens(response: NextResponse): void {
  response.cookies.delete(SESSION_COOKIE);
  response.cookies.delete(REFRESH_COOKIE);
}

export function safeNext(raw: string | null | undefined): string {
  // The URL parser drops tabs and newlines and reads a backslash as "/", so it decides.
  const own = "http://own.invalid";
  if (
    typeof raw !== "string" ||
    !raw.startsWith("/") ||
    raw.startsWith("//") ||
    /[\\\t\r\n]/.test(raw)
  )
    return "/";
  return URL.canParse(raw, own) && new URL(raw, own).origin === own ? raw : "/";
}

export function nextLocale(path: string): "en" | "fa" {
  return /^\/fa(?:[/?#]|$)/.test(path) ? "fa" : "en";
}

export function localizedNext(value: string | null | undefined, locale: "en" | "fa"): string {
  const target = new URL(safeNext(value), "http://own.invalid");
  const bare = target.pathname.replace(/^\/(?:en|fa)(?=\/|$)/, "") || "/";
  const path = bare.startsWith("//") ? "/" : bare;
  const localized = locale === "fa" ? "/fa" + (path === "/" ? "" : path) : path;
  return localized + target.search + target.hash;
}

export function sameOrigin(request: NextRequest): boolean {
  const origin = request.headers.get("origin");
  if (!origin) return request.headers.get("sec-fetch-site") !== "cross-site";
  return origin === new URL(env.publicUrl).origin;
}

export function loginPath(locale: string | undefined, next?: string, error?: string): string {
  const base = locale === "fa" ? "/fa/login" : "/login";
  const query = new URLSearchParams({ ...(next ? { next } : {}), ...(error ? { error } : {}) });
  return query.size ? `${base}?${query}` : base;
}
