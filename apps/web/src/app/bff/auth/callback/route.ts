import { type NextRequest, NextResponse } from "next/server";

import { cookieOptions, loginPath, safeNext, type Tokens, writeTokens } from "@/lib/auth";
import { env } from "@/lib/env";
import { ORG_COOKIE, userinfo } from "@/lib/session";
import { PKCE_COOKIE } from "@/lib/session-names";

type Pkce = { verifier: string; state: string; next: string; locale: string };

function parse(raw: string | undefined): Pkce | null {
  if (!raw) return null;
  try {
    return JSON.parse(raw) as Pkce;
  } catch {
    return null;
  }
}

export async function GET(request: NextRequest) {
  const pkce = parse(request.cookies.get(PKCE_COOKIE)?.value);
  const params = request.nextUrl.searchParams;
  // A failed exchange should keep the original destination for this sign-in only.
  const matches = pkce && params.get("state") === pkce.state;
  const retry = loginPath(
    pkce?.locale,
    matches && pkce ? safeNext(pkce.next) : undefined,
    "signin",
  );
  const fail = NextResponse.redirect(new URL(retry, env.publicUrl));
  fail.cookies.delete(PKCE_COOKIE);
  if (!pkce || !matches || !params.get("code")) return fail;
  const resp = await fetch(`${env.oidcInternalUrl}/oauth/token`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      grant_type: "authorization_code",
      code: params.get("code") ?? "",
      code_verifier: pkce.verifier,
      redirect_uri: `${env.publicUrl}/bff/auth/callback`,
      client_id: env.oidcClientId,
    }),
    cache: "no-store",
  }).catch(() => undefined);
  if (!resp?.ok) return fail;
  const tokens = (await resp.json()) as Tokens;
  const user = await userinfo(tokens.access_token).catch(() => null);
  if (!user) return fail;
  const response = NextResponse.redirect(new URL(safeNext(pkce.next), env.publicUrl));
  writeTokens(response, tokens);
  const current = request.cookies.get(ORG_COOKIE)?.value;
  const org = user.orgs.find((o) => o.id === current) ?? user.orgs[0];
  if (org) response.cookies.set(ORG_COOKIE, org.id, cookieOptions(60 * 60 * 24 * 365));
  response.cookies.delete(PKCE_COOKIE);
  return response;
}
