"use client";

import { useQuery } from "@tanstack/react-query";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { EmptyState, Skeleton } from "@resana/ui/feedback";
import { Bot, Lock, Plus, RotateCcw, Search, SlidersHorizontal, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { type MouseEvent, useRef, useState } from "react";

import { CollectionIntro, CollectionReview } from "@/components/product-scene";
import { PageHeader } from "@/components/page-header";
import { useSession } from "@/components/shell/session-context";
import { usePools } from "@/components/talent/add-to-pool";
import { Link, useRouter } from "@/i18n/navigation";
import { api, type Schemas, sendJson } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useAction } from "@/lib/use-api";

import { PoolForm } from "./pool-form";
import { STAGES, type Stage, type StageCounts, StageSummary } from "./stages";

export function PoolsPage({ copilot = null }: { copilot?: string | null }) {
  const t = useTranslations("pools");
  const f = useFormat();
  const router = useRouter();
  const { atLeast, user, org } = useSession();
  const shared = useQuery({
    queryKey: ["shared-org", org?.id, user.sub],
    enabled: Boolean(copilot && org && atLeast("recruiter")),
    queryFn: async () => (await api.GET("/v1/me")).data,
    retry: false,
  });
  const coreOrg = org && shared.data?.org_id === org.id ? shared.data.shared_org_id : null;
  const pools = usePools();
  const [open, setOpen] = useState(false);
  const opener = useRef<HTMLButtonElement>(null);
  function openForm(event: MouseEvent<HTMLButtonElement>) {
    opener.current = event.currentTarget;
    setOpen(true);
  }
  const fa = f.locale === "fa";
  const [filters, setFilters] = useState<Record<string, string>>({});
  const update = (key: string, value: string) =>
    setFilters((previous) => ({ ...previous, [key]: value }));
  const controls = [
    { key: "stage", label: t("stageFilter"), options: STAGES.map((s) => [s, t(`stages.${s}`)]) },
    {
      key: "owner",
      label: fa ? "مسئول" : "Owner",
      options: [
        ["mine", fa ? "من" : "Mine"],
        ["others", fa ? "همکاران" : "Colleagues"],
      ],
    },
    {
      key: "access",
      label: fa ? "دسترسی" : "Visibility",
      options: [
        ["team", fa ? "تیمی" : "Team"],
        ["private", t("private")],
      ],
    },
    {
      key: "origin",
      label: fa ? "منبع" : "Origin",
      options: [
        ["mission", t("fromMission")],
        ["other", fa ? "بدون مأموریت" : "No mission"],
      ],
    },
    {
      key: "size",
      label: fa ? "تعداد اعضا" : "Membership",
      options: [
        ["empty", fa ? "خالی" : "Empty"],
        ["populated", fa ? "دارای عضو" : "Has members"],
      ],
    },
  ];
  const query = filters.q?.trim().toLowerCase();
  const matches = pools.data?.filter(
    (pool) =>
      (!query || (pool.name + " " + (pool.description || "")).toLowerCase().includes(query)) &&
      (!filters.stage || (pool.stage_counts[filters.stage as Stage] ?? 0) > 0) &&
      (!filters.owner || (filters.owner === "mine") === (pool.owner_id === user.sub)) &&
      (!filters.access || pool.visibility === filters.access) &&
      (!filters.origin || (filters.origin === "mission") === Boolean(pool.mission_id)) &&
      (!filters.size || (filters.size === "empty") === (pool.member_count === 0)),
  );
  const active = Object.entries(filters).filter(([, value]) => value.trim());
  const create = useAction({
    mutationFn: (draft: object) => sendJson<Schemas["PoolOut"]>("POST", "/v1/pools", draft),
    invalidate: [["pools"]],
    onSuccess: (pool) => {
      opener.current = null;
      setOpen(false);
      router.push(`/pools/${pool.id}`);
    },
  });
  return (
    <>
      <CollectionIntro>
        <PageHeader
          className="collection-title"
          title={t("title")}
          description={t("description")}
          actions={
            atLeast("recruiter") ? (
              <>
                <CollectionReview endpoint={copilot} org={coreOrg} locale={f.locale} />
                <Button variant="primary" onClick={openForm}>
                  <Plus aria-hidden />
                  {t("new")}
                </Button>
              </>
            ) : null
          }
        />
      </CollectionIntro>
      {pools.data?.length ? (
        <div className="daily-actions" role="search" aria-label={t("title")}>
          <div className="daily-filter-bar">
            <label className="daily-search">
              <Search size={16} aria-hidden />
              <input
                type="search"
                value={filters.q ?? ""}
                onChange={(event) => update("q", event.target.value)}
                aria-label={fa ? "جست‌وجوی فهرست‌ها" : "Search pools"}
                placeholder={fa ? "نام یا توضیح فهرست" : "Pool name or description"}
              />
            </label>
            <span role="status">
              {f.n(matches?.length)} {fa ? "از" : "of"} {f.n(pools.data.length)}
            </span>
          </div>
          <details className="mt-3">
            <summary className="flex cursor-pointer items-center gap-2 text-sm font-semibold">
              <SlidersHorizontal size={16} aria-hidden />
              {fa ? "فیلترهای پیشرفته" : "Advanced filters"}
            </summary>
            <div className="daily-criteria">
              {controls.map((control) => (
                <label key={control.key}>
                  {control.label}
                  <select
                    value={filters[control.key] ?? ""}
                    onChange={(event) => update(control.key, event.target.value)}
                  >
                    <option value="">{fa ? "همه" : "All"}</option>
                    {control.options.map(([value, label]) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>
              ))}
            </div>
          </details>
          {active.length > 0 && (
            <div className="daily-chips">
              {active.map(([key, value]) => {
                const control = controls.find((row) => row.key === key);
                const label = control?.options.find(([id]) => id === value)?.[1] ?? value;
                return (
                  <button
                    key={key}
                    type="button"
                    aria-label={(fa ? "حذف " : "Remove ") + label}
                    onClick={() => update(key, "")}
                  >
                    <bdi>{label}</bdi>
                    <X size={14} aria-hidden />
                  </button>
                );
              })}
              <button type="button" className="daily-reset" onClick={() => setFilters({})}>
                <RotateCcw size={14} aria-hidden />
                {fa ? "حذف همهٔ فیلترها" : "Reset filters"}
              </button>
            </div>
          )}
          {!matches?.length && (
            <p role="status">
              {fa
                ? "فهرست مطابقی پیدا نشد. یک فیلتر را بردارید."
                : "No matching pools. Remove a filter to broaden the search."}
            </p>
          )}
        </div>
      ) : null}
      {pools.isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="rounded-card h-36" />
          ))}
        </div>
      ) : null}
      {pools.data && pools.data.length === 0 ? (
        <EmptyState
          art="people"
          title={t("empty")}
          description={t("emptyBody")}
          action={
            atLeast("recruiter") ? (
              <Button variant="primary" onClick={openForm}>
                <Plus aria-hidden />
                {t("new")}
              </Button>
            ) : null
          }
        />
      ) : null}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {matches?.map((pool) => (
          <Link key={pool.id} href={`/pools/${pool.id}`} className="group">
            <Card className="group-hover:border-fg/20 relative flex h-full flex-col gap-3 overflow-hidden p-5 transition-colors">
              <div className="flex items-start justify-between gap-3">
                <h2 className="group-hover:text-accent text-base font-bold">{pool.name}</h2>
                <span className="flex shrink-0 items-center gap-1">
                  {pool.mission_id ? (
                    <Badge tone="violet">
                      <Bot aria-hidden />
                      {t("fromMission")}
                    </Badge>
                  ) : null}
                  {pool.visibility === "private" ? (
                    <Badge>
                      <Lock aria-hidden />
                      {t("private")}
                    </Badge>
                  ) : null}
                </span>
              </div>
              {pool.description ? (
                <p className="text-muted line-clamp-2 text-sm">{pool.description}</p>
              ) : null}
              <StageSummary
                counts={pool.stage_counts as StageCounts}
                total={pool.member_count}
                className="mt-1"
              />
              <div className="border-line mt-auto flex items-center justify-between border-t pt-3 text-sm">
                <span className="font-bold">{t("members", { count: pool.member_count })}</span>
                <span className="text-muted text-xs">{f.ago(pool.created_at)}</span>
              </div>
            </Card>
          </Link>
        ))}
      </div>
      {open ? (
        <PoolForm
          open={open}
          onOpenChange={setOpen}
          returnFocus={opener}
          title={t("new")}
          pending={create.isPending}
          onSubmit={(d) => create.mutate(d)}
        />
      ) : null}
    </>
  );
}
