"use client";

import { createContext, type ReactNode, useContext } from "react";

import { QueryScope } from "@/components/providers/query-scope";

export type ClientOrg = { id: string; name: string; name_en: string; role: string };
export type ClientUser = {
  sub: string;
  name: string;
  name_en: string;
  email: string;
  title: string;
  orgs: ClientOrg[];
  ops: boolean;
};
export type ClientSession = { user: ClientUser; org: ClientOrg | null };

const SessionContext = createContext<ClientSession | null>(null);

export function SessionProvider({
  value,
  children,
}: {
  value: ClientSession;
  children: ReactNode;
}) {
  const key = JSON.stringify([value.user.sub, value.org?.id, value.org?.role, value.user.ops]);
  return (
    <SessionContext.Provider value={value}>
      <QueryScope key={key}>{children}</QueryScope>
    </SessionContext.Provider>
  );
}

const RANK: Record<string, number> = {
  viewer: 0,
  hiring_manager: 1,
  recruiter: 2,
  admin: 3,
  owner: 4,
};

export function useSession() {
  const ctx = useContext(SessionContext);
  if (!ctx) throw new Error("useSession outside SessionProvider");
  const role = ctx.org?.role ?? "viewer";
  return {
    ...ctx,
    role,
    atLeast: (r: keyof typeof RANK) => (RANK[role] ?? 0) >= (RANK[r] ?? 99),
    isAdmin: role === "owner" || role === "admin",
  };
}
