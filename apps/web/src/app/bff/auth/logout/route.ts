import { type NextRequest, NextResponse } from "next/server";

import { clearTokens, sameOrigin } from "@/lib/auth";
import { revokeRefresh } from "@/lib/oidc";
import { env } from "@/lib/env";
import { REFRESH_COOKIE } from "@/lib/session-names";

export async function POST(request: NextRequest) {
  if (!sameOrigin(request)) return NextResponse.json({ error: "forbidden" }, { status: 403 });
  const refresh = request.cookies.get(REFRESH_COOKIE)?.value;
  if (refresh) await revokeRefresh(refresh);
  const logout = new URL("/oauth/logout", env.oidcIssuer);
  logout.search = new URLSearchParams({
    client_id: env.oidcClientId,
    post_logout_redirect_uri: `${env.publicUrl}/bff/auth/signed-out`,
  }).toString();
  const response = NextResponse.redirect(logout, { status: 303 });
  clearTokens(response);
  return response;
}
