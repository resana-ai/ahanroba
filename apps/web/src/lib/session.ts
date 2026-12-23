import "server-only";

import { cookies } from "next/headers";

import { env } from "./env";
import { ORG_COOKIE, REFRESH_COOKIE, SESSION_COOKIE } from "./session-names";

export type Org = { id: string; name: string; name_en: string; role: string };
export type SessionUser = {
  sub: string;
  name: string;
  name_en: string;
  email: string;
  title: string;
  orgs: Org[];
  ops: boolean;
};
export type Session = { token: string; user: SessionUser; org: Org | null };

export async function readToken(): Promise<string | null> {
  return (await cookies()).get(SESSION_COOKIE)?.value ?? null;
}

export async function hasRefresh(): Promise<boolean> {
  return Boolean((await cookies()).get(REFRESH_COOKIE)?.value);
}

export async function readOrgId(): Promise<string | null> {
  return (await cookies()).get(ORG_COOKIE)?.value ?? null;
}

export async function userinfo(token: string): Promise<SessionUser | null> {
  const resp = await fetch(`${env.oidcInternalUrl}/oauth/userinfo`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
  });
  if (!resp.ok) return null;
  return (await resp.json()) as SessionUser;
}

export async function getSession(): Promise<Session | null> {
  const token = await readToken();
  if (!token) return null;
  const user = await userinfo(token);
  if (!user) return null;
  const orgId = await readOrgId();
  const org = user.orgs.find((o) => o.id === orgId) ?? user.orgs[0] ?? null;
  return { token, user, org };
}

export { ORG_COOKIE, REFRESH_COOKIE, SESSION_COOKIE };
