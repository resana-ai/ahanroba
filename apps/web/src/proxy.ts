import { validPagePath } from "./lib/route-segments";
import createMiddleware from "next-intl/middleware";
import { NextRequest, NextResponse } from "next/server";

import { routing } from "./i18n/routing";
import { contentSecurityPolicy, newNonce } from "./lib/csp";
import { REFRESH_COOKIE, SESSION_COOKIE } from "./lib/session-names";

const intl = createMiddleware(routing);
const PUBLIC = [
  /^\/((en|fa)\/)?docs\/?$/,
  /^\/((en|fa)\/)?login\/?$/,
  /^\/((en|fa)\/)?p(\/.*)?$/,
  /^\/((en|fa)\/)?offline\/?$/,
];

export default function proxy(request: NextRequest): NextResponse {
  const { pathname, search } = request.nextUrl;
  if (!validPagePath(pathname)) return new NextResponse(null, { status: 404 });
  const isPublic = PUBLIC.some((re) => re.test(pathname));
  const params = new URLSearchParams(search);
  let next = pathname + search;
  if (params.has("_rsc")) {
    params.delete("_rsc");
    next = pathname + (params.size ? "?" + params.toString() : "");
  }
  if (!isPublic && !request.cookies.get(SESSION_COOKIE)?.value) {
    if (request.cookies.get(REFRESH_COOKIE)) {
      const url = new URL("/bff/auth/refresh", request.url);
      url.searchParams.set("next", next);
      return NextResponse.redirect(url);
    }
    const prefix = pathname === "/fa" || pathname.startsWith("/fa/") ? "/fa" : "";
    const url = new URL(`${prefix}/login`, request.url);
    url.searchParams.set("next", next);
    return NextResponse.redirect(url);
  }
  if (!isPublic) request.headers.set("x-ahanroba-request-path", next);
  else request.headers.delete("x-ahanroba-request-path");
  const nonce = newNonce();
  const policy = contentSecurityPolicy(
    nonce,
    process.env.OIDC_ISSUER,
    process.env.NODE_ENV !== "production",
    process.env.STORAGE_PUBLIC_URL,
  );
  const forwarded = new Headers(request.headers);
  forwarded.set("x-nonce", nonce);
  forwarded.set("Content-Security-Policy", policy);
  const response = intl(new NextRequest(request, { headers: forwarded }));
  response.headers.set("Content-Security-Policy", policy);
  return response;
}

export const config = {
  matcher: ["/((?!api|bff|healthz|_next|_vercel|.*\\..*).*)"],
};
