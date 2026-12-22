"use client";

import { buttonVariants } from "@resana/ui/button";
import { ExternalLink } from "lucide-react";
import { useTranslations } from "next-intl";

import { Section } from "./parts";

const DOES = ["capture", "dedupe", "github"] as const;

export function CompanionSection({ hireCoreUrl }: { hireCoreUrl: string | null }) {
  const t = useTranslations("settings.companion");
  return (
    <Section
      title={t("title")}
      description={t("body")}
      actions={
        hireCoreUrl ? (
          <a
            href={`${hireCoreUrl}/account/companion`}
            target="_blank"
            rel="noopener noreferrer"
            className={buttonVariants({ variant: "primary", size: "sm" })}
          >
            {t("pair")}
            <ExternalLink className="size-3.5" aria-hidden />
          </a>
        ) : null
      }
    >
      {hireCoreUrl ? null : <p className="text-muted text-sm">{t("standalone")}</p>}
      <ul className="grid gap-3 sm:grid-cols-3">
        {DOES.map((key) => (
          <li key={key} className="rounded-control border-line border p-3 text-sm">
            <span className="block font-semibold">{t(`does.${key}.title`)}</span>
            <span className="text-muted block">{t(`does.${key}.body`)}</span>
          </li>
        ))}
      </ul>
      <p className="text-muted text-xs">{t("privacy")}</p>
      {hireCoreUrl ? (
        <p className="text-sm">
          {t("servicesBody")}{" "}
          <a
            href={`${hireCoreUrl}/integrations`}
            target="_blank"
            rel="noopener noreferrer"
            className="text-accent font-medium underline-offset-2 hover:underline"
          >
            {t("servicesManage")}
          </a>
        </p>
      ) : null}
    </Section>
  );
}
