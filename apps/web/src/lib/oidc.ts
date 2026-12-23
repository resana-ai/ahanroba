import "server-only";

import type { Tokens } from "./auth";
import { env } from "./env";

import { endRenewal, shareRenewal } from "./renewal";

/** Core is there to sign in with; asked before the browser is sent away. */
export function coreAnswers(): Promise<boolean> {
  return fetch(`${env.oidcInternalUrl}/.well-known/openid-configuration`, {
    cache: "no-store",
    signal: AbortSignal.timeout(5_000),
  }).then(
    (resp) => resp.ok,
    () => false,
  );
}

async function exchange(refresh: string): Promise<Tokens | null> {
  const resp = await fetch(`${env.oidcInternalUrl}/oauth/token`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      grant_type: "refresh_token",
      refresh_token: refresh,
      client_id: env.oidcClientId,
    }),
    cache: "no-store",
    signal: AbortSignal.timeout(10_000),
  });
  // Core down or busy is no reason to sign somebody out; only a refused token is
  if (resp.status >= 500 || resp.status === 429) throw new Error(`Core answered ${resp.status}`);
  if (!resp.ok) return null;
  return (await resp.json()) as Tokens;
}

export function refreshTokens(refresh: string): Promise<Tokens | null> {
  return shareRenewal(refresh, () => exchange(refresh));
}

export async function revokeRefresh(refresh: string): Promise<void> {
  await endRenewal(refresh).catch(() => undefined);
  await fetch(`${env.oidcInternalUrl}/oauth/revoke`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      token: refresh,
      token_type_hint: "refresh_token",
      client_id: env.oidcClientId,
    }),
    cache: "no-store",
    signal: AbortSignal.timeout(3_000), // a slow Core never holds up signing out
  }).catch(() => undefined);
}
