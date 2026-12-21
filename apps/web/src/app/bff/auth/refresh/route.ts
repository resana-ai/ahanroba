import { type NextRequest, NextResponse } from "next/server";

import { clearTokens, loginPath, nextLocale, safeNext, writeTokens } from "@/lib/auth";
import { refreshTokens } from "@/lib/oidc";
import { env } from "@/lib/env";
import { REFRESH_COOKIE } from "@/lib/session-names";

export async function GET(request: NextRequest) {
  const next = safeNext(request.nextUrl.searchParams.get("next"));
  const locale = nextLocale(next);
  const refresh = request.cookies.get(REFRESH_COOKIE)?.value;
  const tokens = refresh ? await refreshTokens(refresh).catch(() => undefined) : null;
  if (tokens === undefined) {
    // the session is kept: the next page asks Core again
    return NextResponse.redirect(new URL(loginPath(locale, next, "signin"), env.publicUrl));
  }
  if (!tokens) {
    const response = NextResponse.redirect(new URL(loginPath(locale, next), env.publicUrl));
    clearTokens(response);
    return response;
  }
  const response = NextResponse.redirect(new URL(next, env.publicUrl));
  writeTokens(response, tokens);
  return response;
}
