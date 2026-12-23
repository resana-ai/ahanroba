"use client";

import { useQuery } from "@tanstack/react-query";
import { useLocale } from "next-intl";

import { api } from "./api/client";

export function useMembers() {
  return useQuery({
    queryKey: ["members"],
    queryFn: async () => (await api.GET("/v1/members")).data ?? [],
    staleTime: 5 * 60_000,
  });
}

export function useMemberName() {
  const locale = useLocale();
  const { data } = useMembers();
  return (id: string | null | undefined) => {
    if (!id) return null;
    const member = data?.find((m) => m.user_id === id);
    if (!member) return null;
    return locale === "en" ? member.name_en || member.name : member.name;
  };
}
