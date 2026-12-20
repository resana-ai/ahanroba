import { headers } from "next/headers";
import { loginPath, safeNext } from "@/lib/auth";
import { redirect as hardRedirect } from "next/navigation";
import { setRequestLocale } from "next-intl/server";
import type { ReactNode } from "react";

import { AppShell } from "@/components/shell/app-shell";
import { env } from "@/lib/env";
import { copilotUrl } from "@/lib/copilot";
import { getSession, hasRefresh } from "@/lib/session";

export default async function AppLayout({
  children,
  params,
}: {
  children: ReactNode;
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const session = await getSession();
  if (!session) {
    const path = (await headers()).get("x-ahanroba-request-path");
    const next = path ? safeNext(path) : locale === "fa" ? "/fa" : "/";
    if (await hasRefresh()) hardRedirect(`/bff/auth/refresh?next=${encodeURIComponent(next)}`);
    hardRedirect(loginPath(locale, next));
  }
  return (
    <AppShell
      session={{ user: session.user, org: session.org }}
      copilotUrl={copilotUrl()}
      agentEnabled={Boolean(env.hireCoreUrl)}
    >
      {children}
    </AppShell>
  );
}
