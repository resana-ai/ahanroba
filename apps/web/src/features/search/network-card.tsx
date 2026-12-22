"use client";

import { Badge } from "@resana/ui/badge";
import { buttonVariants } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { Eye, Globe2, MapPin, Send } from "lucide-react";
import { useTranslations } from "next-intl";

import { Link } from "@/i18n/navigation";
import type { Schemas } from "@/lib/api/client";

type Net = Schemas["NetworkResult"];

export function NetworkCard({ item }: { item: Net }) {
  const t = useTranslations("network");
  const tt = useTranslations("talent");
  const profileId = item.network_ref.replace(/^network:/, "");
  return (
    <Card className="flex h-full flex-col gap-3 p-4">
      <div className="flex items-start justify-between gap-2">
        <div className="flex min-w-0 items-start gap-3">
          <span className="bg-flow rtl:bg-flow-rtl flex size-10 shrink-0 items-center justify-center rounded-full text-white">
            <Globe2 className="size-5" aria-hidden />
          </span>
          <div className="min-w-0">
            <p className="font-bold">{item.headline ?? t("anonymous")}</p>
            <p className="text-muted flex flex-wrap items-center gap-x-2 text-xs">
              {item.city ? (
                <span className="inline-flex items-center gap-0.5">
                  <MapPin className="size-3" aria-hidden />
                  {item.city}
                </span>
              ) : null}
              {item.remote_ok ? <span className="text-accent">{tt("remote")}</span> : null}
              {item.experience_years != null ? (
                <span className="num">{tt("years", { count: item.experience_years })}</span>
              ) : null}
            </p>
          </div>
        </div>
        <span className="flex shrink-0 flex-col items-end gap-1">
          {item.viewed ? (
            <Badge>
              <Eye aria-hidden />
              {t("viewed")}
            </Badge>
          ) : null}
          {item.request_status ? (
            <Badge
              tone={
                item.request_status === "accepted"
                  ? "success"
                  : item.request_status === "declined"
                    ? "danger"
                    : "copper"
              }
            >
              <Send aria-hidden />
              {t(`requestStatus.${item.request_status}`)}
            </Badge>
          ) : null}
        </span>
      </div>
      {item.summary ? (
        <p className="text-muted line-clamp-3 text-sm text-pretty">{item.summary}</p>
      ) : null}
      {item.skills.length ? (
        <ul className="flex flex-wrap gap-1">
          {item.skills.slice(0, 8).map((s) => (
            <li
              key={s}
              className="latin bg-sky/10 dark:text-sky rounded-full px-2 py-0.5 text-xs text-sky-700"
            >
              {s}
            </li>
          ))}
        </ul>
      ) : null}
      <div className="mt-auto flex items-center justify-between gap-2 pt-1">
        <span className="text-muted text-xs">{item.viewed ? t("freeAgain") : t("costsView")}</span>
        <Link
          href={`/network/${profileId}`}
          className={buttonVariants({ variant: "soft", size: "sm" })}
        >
          <Eye aria-hidden />
          {t("open")}
        </Link>
      </div>
    </Card>
  );
}
