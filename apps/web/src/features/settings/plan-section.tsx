"use client";

import { Badge } from "@resana/ui/badge";
import { Button, buttonVariants } from "@resana/ui/button";
import { Progress, Skeleton } from "@resana/ui/feedback";
import { useQuery } from "@tanstack/react-query";
import { ExternalLink } from "lucide-react";
import { useTranslations } from "next-intl";

import { useSession } from "@/components/shell/session-context";
import { getJson } from "@/lib/api/client";
import { useFormat } from "@/lib/format";

import { Section } from "./parts";

type Quota = {
  used: number;
  reserved?: number;
  limit: number | boolean | null;
  ratio: number | null;
  metered?: boolean;
  builtin?: boolean;
};
type Usage = {
  plan: string | null;
  plan_unavailable?: boolean;
  self_service?: boolean;
  seats: number | null;
} & Partial<Record<(typeof KEYS)[number], Quota>>;

const KEYS = [
  "records",
  "network_views",
  "network_requests",
  "campaign_emails",
  "active_campaigns",
  "missions",
  "saved_search_alerts",
  "sms_segments",
] as const;

export function PlanSection({ coreUrl }: { coreUrl: string }) {
  const t = useTranslations("settings.plan");
  const common = useTranslations("common");
  const f = useFormat();
  const { user, org, role } = useSession();
  const usage = useQuery({
    queryKey: ["usage", org?.id, user.sub, role],
    enabled: !!org,
    queryFn: async () => (await getJson<Usage>("/v1/usage")).data,
  });
  const data = !org || usage.isError ? undefined : usage.data;
  const retry = (
    <Button
      type="button"
      variant="outline"
      disabled={usage.isFetching}
      onClick={() => void usage.refetch()}
    >
      {common("retry")}
    </Button>
  );
  return (
    <Section
      title={t("title")}
      description={t("hint")}
      actions={
        role === "owner" && org ? (
          <a
            href={`${coreUrl}/orgs/${encodeURIComponent(org.id)}${data?.self_service ? "/billing?product=ahanroba" : ""}`}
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
      {!org ? (
        <p role="status">{t("selectOrg")}</p>
      ) : usage.isError ? (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span role="alert">{t("failed")}</span>
          {retry}
        </div>
      ) : !data ? (
        <Skeleton className="h-48" />
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-2">
            {data.plan_unavailable ? (
              <>
                <span role="status" className="text-sm">
                  {t("unavailable")}
                </span>
                {retry}
              </>
            ) : data.plan ? (
              <Badge tone="flow">
                {t.has(`plans.${data.plan}`) ? t(`plans.${data.plan}`) : data.plan}
              </Badge>
            ) : (
              <span className="text-sm">{t("noPlan")}</span>
            )}
            {!data.plan_unavailable && data.plan && data.seats != null ? (
              <Badge>{t("seats", { count: Number(data.seats) })}</Badge>
            ) : null}
          </div>
          {data.self_service ? (
            <details className="rounded-control border-line border px-3">
              <summary className="min-h-11 cursor-pointer py-3 font-medium">{t("pricing")}</summary>
              <dl className="grid gap-3 text-sm sm:grid-cols-2">
                {(["recruiter", "agency", "enterprise"] as const).map((tier) => (
                  <div key={tier}>
                    <dt className="font-semibold">{t(`plans.ahanroba-${tier}`)}</dt>
                    <dd className="text-muted mt-1">{t(`price.${tier}`)}</dd>
                  </div>
                ))}
              </dl>
              <p className="text-muted py-3 text-xs leading-6">{t("terms")}</p>
            </details>
          ) : null}
          <div className="grid gap-4 sm:grid-cols-2">
            {KEYS.map((key) => {
              const q = data[key];
              if (!q || typeof q !== "object") return null;
              const limit = !data.plan_unavailable && typeof q.limit === "number" ? q.limit : null;
              const reserved = q.reserved ?? 0;
              return (
                <div
                  key={key}
                  className="rounded-control border-line flex flex-col gap-1.5 border p-3"
                >
                  <div className="flex items-center justify-between gap-2 text-sm">
                    <span className="font-medium">{t(`keys.${key}`)}</span>
                    <span dir="ltr" className="num text-muted shrink-0 text-xs">
                      {f.n(q.used)}
                      {limit != null ? ` / ${f.n(limit)}` : q.metered ? ` · ${t("metered")}` : ""}
                    </span>
                  </div>
                  {reserved > 0 ? (
                    <p className="text-muted text-xs">{t("reserved", { count: f.n(reserved) })}</p>
                  ) : null}
                  {q.builtin && !data.plan_unavailable ? (
                    <p className="text-muted text-xs">{t("builtin")}</p>
                  ) : null}
                  {limit != null && limit > 0 ? (
                    <Progress
                      value={Math.min(100, Math.round(((q.used + reserved) / limit) * 100))}
                      label={t(`keys.${key}`)}
                    />
                  ) : null}
                  {limit === 0 ? (
                    <p className="text-muted text-xs">{t("disabled")}</p>
                  ) : limit != null && q.ratio != null && q.ratio >= 0.8 ? (
                    <p className="text-copper-700 dark:text-copper text-xs">
                      {q.ratio >= 1 ? t("exhausted") : t("nearLimit")}
                    </p>
                  ) : null}
                </div>
              );
            })}
          </div>
        </>
      )}
    </Section>
  );
}
