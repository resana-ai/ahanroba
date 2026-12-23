"use client";

import { useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";

import { getJson, type Schemas, sendJson } from "@/lib/api/client";
import { useAction } from "@/lib/use-api";

export type OrgSettings = Schemas["OrgSettings"];
export type UserSettings = Schemas["UserSettings"];

export function useOrgSettings(enabled = true) {
  const tc = useTranslations("common");
  const query = useQuery({
    queryKey: ["org-settings"],
    enabled,
    queryFn: () => getJson<OrgSettings>("/v1/settings"),
  });
  const save = useAction({
    mutationFn: (patch: Partial<OrgSettings>) =>
      sendJson<OrgSettings>(
        "PATCH",
        "/v1/settings",
        patch,
        query.data?.etag ? { "If-Match": query.data.etag } : undefined,
      ),
    invalidate: [["org-settings"]],
    success: tc("saved"),
  });
  return { query, settings: query.data?.data, save };
}

export function useUserSettings() {
  const tc = useTranslations("common");
  const query = useQuery({
    queryKey: ["me-settings"],
    queryFn: () => getJson<UserSettings>("/v1/me/settings"),
  });
  const save = useAction({
    mutationFn: (patch: Partial<UserSettings>) =>
      sendJson<UserSettings>("PATCH", "/v1/me/settings", patch),
    invalidate: [["me-settings"]],
    success: tc("saved"),
  });
  return { query, settings: query.data?.data, save };
}
