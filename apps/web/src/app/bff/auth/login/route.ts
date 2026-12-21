import { createHash, randomBytes } from "node:crypto";

import { type NextRequest, NextResponse } from "next/server";

import { cookieOptions, localizedNext, loginPath, nextLocale, safeNext } from "@/lib/auth";
import { env } from "@/lib/env";
import { coreAnswers } from "@/lib/oidc";
import { PKCE_COOKIE } from "@/lib/session-names";

export async function GET(request: NextRequest) {
  const verifier = randomBytes(48).toString("base64url");
  const state = randomBytes(24).toString("base64url");
  const challenge = createHash("sha256").update(verifier).digest("base64url");
  const choice = request.nextUrl.searchParams.get("locale");
  const destination = safeNext(request.nextUrl.searchParams.get("next"));
  const locale = choice === "fa" || choice === "en" ? choice : nextLocale(destination);
  const next = localizedNext(destination, locale);
  if (!(await coreAnswers())) {
    return NextResponse.redirect(new URL(loginPath(locale, next, "signin"), env.publicUrl));
  }
  const authorize = new URL("/oauth/authorize", env.oidcIssuer);
  authorize.search = new URLSearchParams({
    response_type: "code",
    client_id: env.oidcClientId,
    redirect_uri: `${env.publicUrl}/bff/auth/callback`,
    // The bundled issuer expands "ahanroba". Shared Core uses the explicit wildcard.
    scope:
      "openid profile email offline_access ahanroba ahanroba.* core.ai:use core.agents:write core.approvals:write",
    state,
    code_challenge: challenge,
    code_challenge_method: "S256",
    ui_locales: locale,
  }).toString();
  const response = NextResponse.redirect(authorize);
  response.headers.set("Referrer-Policy", "no-referrer");
  response.cookies.set(
    PKCE_COOKIE,
    JSON.stringify({ verifier, state, next, locale }),
    cookieOptions(600),
  );
  return response;
}
