"use client";

import { Badge } from "@resana/ui/badge";
import { Button, buttonVariants } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { EmptyState, Skeleton } from "@resana/ui/feedback";
import { Input, controlClass } from "@resana/ui/input";
import { Bot, Plus, Search, X } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";

import { LoadMore } from "@/components/data/load-more";
import { StatusBadge } from "@/components/data/status-badge";
import { PageHeader } from "@/components/page-header";
import { useSession } from "@/components/shell/session-context";
import { Link, useRouter } from "@/i18n/navigation";
import { getJson, qs, type Schemas } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useMemberName } from "@/lib/members";
import { type Page, usePaged } from "@/lib/paged";

import { CampaignRetry } from "./campaign-retry";
import { CAMPAIGN_GOALS, CAMPAIGN_STATES, campaignFilters } from "./filters";

type Campaign = Schemas["CampaignOut"];

function Meter({
  label,
  value,
  total,
  tone,
}: {
  label: string;
  value: number;
  total: number;
  tone: string;
}) {
  const f = useFormat();
  const pct = total ? Math.round((value / total) * 100) : 0;
  return (
    <div className="flex flex-col gap-1">
      <div className="flex items-center justify-between text-xs">
        <span className="text-muted">{label}</span>
        <span className="num font-bold">{f.n(value)}</span>
      </div>
      <div className="bg-surface-2 h-1.5 overflow-hidden rounded-full" aria-hidden>
        <div className={`h-full rounded-full ${tone}`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

export function CampaignsPage() {
  const t = useTranslations("campaigns");
  const tc = useTranslations("common");
  const f = useFormat();
  const memberName = useMemberName();
  const { atLeast } = useSession();
  const router = useRouter();
  const filters = campaignFilters(useSearchParams());
  const applied = qs(filters);
  const list = usePaged<Campaign>(
    ["campaigns", filters],
    async (cursor) =>
      (await getJson<Page<Campaign>>(`/v1/campaigns${qs({ ...filters, cursor, limit: 24 })}`)).data,
  );
  return (
    <>
      <PageHeader
        title={t("title")}
        description={t("description")}
        actions={
          atLeast("recruiter") ? (
            <Link href="/campaigns/new" className={buttonVariants({ variant: "primary" })}>
              <Plus aria-hidden />
              {t("new")}
            </Link>
          ) : null
        }
      />
      <form
        key={applied}
        aria-label={t("filterLabel")}
        role="search"
        className="mb-5 grid grid-cols-2 items-end gap-3 lg:grid-cols-[minmax(10rem,1fr)_minmax(8rem,auto)_minmax(8rem,auto)_auto]"
        onSubmit={(event) => {
          event.preventDefault();
          const values = new FormData(event.currentTarget);
          const search = new URLSearchParams();
          for (const field of ["q", "goal", "status"]) {
            const value = values.get(field);
            if (typeof value === "string") search.set(field, value);
          }
          const next = qs(campaignFilters(search));
          if (applied !== next) router.push(`/campaigns${next}`, { scroll: false });
        }}
      >
        <label className="col-span-2 flex min-w-0 flex-col gap-1.5 text-sm font-medium lg:col-span-1">
          {t("filterQuery")}
          <Input
            className="h-11"
            name="q"
            type="search"
            defaultValue={filters.q}
            maxLength={100}
            placeholder={t("filterHint")}
            autoComplete="off"
          />
        </label>
        <label className="flex min-w-0 flex-col gap-1.5 text-sm font-medium">
          {t("goalLabel")}
          <select className={`${controlClass} h-11`} name="goal" defaultValue={filters.goal}>
            <option value="">{tc("all")}</option>
            {CAMPAIGN_GOALS.map((goal) => (
              <option key={goal} value={goal}>
                {t(`goal.${goal}`)}
              </option>
            ))}
          </select>
        </label>
        <label className="flex min-w-0 flex-col gap-1.5 text-sm font-medium">
          {t("filterStatus")}
          <select className={`${controlClass} h-11`} name="status" defaultValue={filters.status}>
            <option value="">{tc("all")}</option>
            {CAMPAIGN_STATES.map((status) => (
              <option key={status} value={status}>
                {t(`status.${status}`)}
              </option>
            ))}
          </select>
        </label>
        <div className="col-span-2 flex flex-wrap gap-2 lg:col-span-1">
          <Button type="submit" className="h-11">
            <Search aria-hidden /> {t("filterApply")}
          </Button>
          {applied ? (
            <Link
              href="/campaigns"
              scroll={false}
              className={buttonVariants({ variant: "ghost", className: "h-11" })}
            >
              <X aria-hidden /> {t("filterClear")}
            </Link>
          ) : null}
        </div>
      </form>
      {list.isError && !list.isFetchNextPageError ? (
        <CampaignRetry
          error={list.error}
          pending={list.isFetching}
          retry={() => void list.refetch()}
        />
      ) : null}
      {list.isLoading ? (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="rounded-card h-48" />
          ))}
        </div>
      ) : null}
      {!list.isLoading && !list.isError && list.items.length === 0 ? (
        <EmptyState
          art="plane"
          title={applied ? t("filterNone") : t("empty")}
          description={applied ? t("filterResetHint") : t("emptyBody")}
          action={
            !applied && atLeast("recruiter") ? (
              <Link href="/campaigns/new" className={buttonVariants({ variant: "primary" })}>
                <Plus aria-hidden />
                {t("new")}
              </Link>
            ) : null
          }
        />
      ) : null}
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {list.items.map((c) => {
          const counts = c.enrollment_counts;
          const total = Object.values(counts).reduce((a, b) => a + b, 0);
          const audience = (c.launch_summary?.audience ?? null) as { included?: number } | null;
          return (
            <Link key={c.id} href={`/campaigns/${c.id}`} className="group">
              <Card className="group-hover:border-fg/20 flex h-full flex-col gap-4 p-5 transition-colors">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <h2 className="group-hover:text-accent truncate text-base font-bold">
                      {c.name}
                    </h2>
                    <p className="text-muted truncate text-xs">
                      {c.role_title ?? t(`goal.${c.goal}`)}
                    </p>
                  </div>
                  <StatusBadge status={c.status} namespace="campaigns.status" />
                </div>
                <div className="flex flex-wrap gap-1.5">
                  <Badge tone="violet">{t(`goal.${c.goal}`)}</Badge>
                  <Badge>{t("stepsCount", { count: c.steps.length })}</Badge>
                  {c.mission_id ? (
                    <Badge tone="sky">
                      <Bot aria-hidden />
                      {t("fromMission")}
                    </Badge>
                  ) : null}
                </div>
                {total ? (
                  <div className="flex flex-col gap-2">
                    <Meter
                      label={t("enrollment.active")}
                      value={(counts.active ?? 0) + (counts.queued ?? 0)}
                      total={total}
                      tone="bg-sky"
                    />
                    <Meter
                      label={t("enrollment.replied")}
                      value={counts.replied ?? 0}
                      total={total}
                      tone="bg-violet"
                    />
                    <Meter
                      label={t("enrollment.unsubscribed")}
                      value={counts.unsubscribed ?? 0}
                      total={total}
                      tone="bg-red-copper"
                    />
                  </div>
                ) : (
                  <p className="text-muted text-sm">
                    {audience?.included != null
                      ? t("audienceCount", { count: audience.included })
                      : t("notLaunched")}
                  </p>
                )}
                <p className="text-muted mt-auto flex items-center justify-between text-xs">
                  <span>{memberName(c.owner_id) ?? ""}</span>
                  <span>{f.ago(c.launched_at ?? c.created_at)}</span>
                </p>
              </Card>
            </Link>
          );
        })}
      </div>
      {list.isFetchNextPageError ? (
        <CampaignRetry
          error={list.error}
          pending={list.isFetching}
          next
          retry={() => void list.fetchNextPage()}
        />
      ) : (
        <LoadMore
          hasNext={Boolean(list.hasNextPage) && !list.isError}
          loading={list.isFetchingNextPage}
          onClick={() => list.fetchNextPage()}
        />
      )}
    </>
  );
}
