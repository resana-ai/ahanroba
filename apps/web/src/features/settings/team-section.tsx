"use client";

import { Badge } from "@resana/ui/badge";
import { buttonVariants } from "@resana/ui/button";
import { Avatar, Skeleton } from "@resana/ui/feedback";
import { ExternalLink } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";

import { useSession } from "@/components/shell/session-context";
import { useMembers } from "@/lib/members";

import { Section } from "./parts";

export function TeamSection({ coreUrl }: { coreUrl: string }) {
  const t = useTranslations("settings.team");
  const tr = useTranslations("shell.role");
  const locale = useLocale();
  const { org, isAdmin, user } = useSession();
  const members = useMembers();
  return (
    <Section
      title={t("title")}
      description={t("hint")}
      actions={
        isAdmin && org ? (
          <a
            href={`${coreUrl}/orgs/${org.id}`}
            target="_blank"
            rel="noopener noreferrer"
            className={buttonVariants({ variant: "outline", size: "sm" })}
          >
            {t("manage")}
            <ExternalLink aria-hidden />
          </a>
        ) : null
      }
    >
      {members.isLoading ? <Skeleton className="h-40" /> : null}
      <ul className="divide-line flex flex-col divide-y">
        {members.data?.map((m) => {
          const name = locale === "en" ? m.name_en || m.name : m.name;
          return (
            <li key={m.user_id} className="flex items-center justify-between gap-3 py-3">
              <span className="flex min-w-0 items-center gap-3">
                <Avatar name={name} size={36} />
                <span className="min-w-0">
                  <span className="block truncate font-medium">
                    {name}
                    {m.user_id === user.sub ? (
                      <span className="text-muted ms-2 text-xs">({t("you")})</span>
                    ) : null}
                  </span>
                  {m.title ? (
                    <span className="text-muted block truncate text-xs">{m.title}</span>
                  ) : null}
                </span>
              </span>
              <Badge tone={m.role === "owner" || m.role === "admin" ? "violet" : "neutral"}>
                {tr.has(m.role) ? tr(m.role) : m.role}
              </Badge>
            </li>
          );
        })}
      </ul>
    </Section>
  );
}
