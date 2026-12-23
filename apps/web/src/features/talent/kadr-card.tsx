"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { SectionTitle } from "@resana/ui/section-title";
import { RefreshCw } from "lucide-react";
import { useTranslations } from "next-intl";

import { type Schemas, sendJson } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useAction } from "@/lib/use-api";

const CLOSED = new Set(["rejected", "withdrawn"]);

/** Where a person sent to Kadr stands. Kadr returns a status and a job title, never its notes. */
export function KadrCard({
  talentId,
  kadr,
  canCheck,
}: {
  talentId: string;
  kadr: Schemas["KadrStatusOut"];
  canCheck: boolean;
}) {
  const t = useTranslations("talent.kadrCard");
  const f = useFormat();
  const check = useAction({
    mutationFn: () =>
      sendJson<Schemas["KadrStatusOut"]>("POST", `/v1/talent/${talentId}/kadr-status`),
    invalidate: [["talent", talentId]],
    success: t("updated"),
  });
  const status = kadr.status;
  return (
    <Card className="flex flex-col gap-3 p-5" aria-busy={check.isPending}>
      <div className="flex items-center justify-between gap-2">
        <SectionTitle className="font-bold">{t("title")}</SectionTitle>
        {status ? (
          <Badge tone={status === "hired" ? "success" : "neutral"}>
            {t.has(`status.${status}`) ? t(`status.${status}`) : status}
          </Badge>
        ) : null}
      </div>
      {kadr.job_title ? <p className="text-sm font-medium">{kadr.job_title}</p> : null}
      <p className="text-muted text-xs">
        {status
          ? [
              kadr.changed_at ? t("since", { when: f.ago(kadr.changed_at) }) : null,
              kadr.checked_at ? t("checked", { when: f.ago(kadr.checked_at) }) : null,
            ]
              .filter(Boolean)
              .join(" · ")
          : t("waiting")}
      </p>
      {!status || !CLOSED.has(status) ? (
        <p className="text-muted text-xs">{t("outreach")}</p>
      ) : null}
      {canCheck ? (
        <Button
          size="sm"
          variant="outline"
          className="w-fit"
          disabled={check.isPending}
          onClick={() => check.mutate(undefined)}
        >
          <RefreshCw aria-hidden />
          {t("refresh")}
        </Button>
      ) : null}
    </Card>
  );
}
