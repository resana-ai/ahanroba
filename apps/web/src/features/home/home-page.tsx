"use client";

import { CopilotWorkflows } from "@/components/copilot-workflows";
import { useQueueSearch } from "@/components/queue-search";
import { DailyActions } from "@/components/daily-actions";
import { ProductScene } from "@/components/product-scene";
import { AiInsight } from "@resana/ui/ai";
import { Badge } from "@resana/ui/badge";
import { Button, buttonVariants } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { cn } from "@resana/ui/cn";
import { Progress, Skeleton, Stat } from "@resana/ui/feedback";
import { SectionTitle } from "@resana/ui/section-title";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowLeft,
  Bot,
  Filter,
  FolderInput,
  History,
  ListChecks,
  Megaphone,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { type FormEvent, useState } from "react";

import { useSession } from "@/components/shell/session-context";
import { usePools } from "@/components/talent/add-to-pool";
import { STAGES, type Stage, type StageCounts, StageSummary } from "@/features/pools/stages";
import { Link, useRouter } from "@/i18n/navigation";
import { api, type Schemas } from "@/lib/api/client";
import { useFormat } from "@/lib/format";

import { fullCount, interestedCount, runningCount } from "./counts";

function Ask() {
  const t = useTranslations("home");
  const router = useRouter();
  const [q, setQ] = useState("");
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (q.trim()) router.push(`/search?q=${encodeURIComponent(q.trim())}`);
  };
  return (
    <form
      onSubmit={submit}
      className="rounded-card border-line bg-surface shadow-glow relative flex w-full max-w-2xl items-center gap-2 border p-2"
    >
      <Sparkles className="text-violet ms-2 size-5 shrink-0" aria-hidden />
      <label htmlFor="ask" className="sr-only">
        {t("ask")}
      </label>
      <input
        id="ask"
        value={q}
        onChange={(e) => setQ(e.target.value)}
        placeholder={t("askPlaceholder")}
        className="placeholder:text-muted h-11 w-full bg-transparent text-base outline-none"
      />
      <Button type="submit" variant="primary" size="md">
        {t("ask")}
        <ArrowLeft className="ltr:rotate-180" aria-hidden />
      </Button>
    </form>
  );
}

function Pipeline() {
  const t = useTranslations("home");
  const pools = usePools();
  const [focus, setFocus] = useState("");
  const [stage, setStage] = useState<Stage>("interested");
  const fa = useLocale() === "fa";
  const fmt = useFormat();
  const label = useTranslations("pools.stages");
  const selected = pools.data?.find((pool) => pool.id === focus);
  const ranked = [...(pools.data ?? [])].sort(
    (a, b) =>
      (b.stage_counts[stage] ?? 0) - (a.stage_counts[stage] ?? 0) || a.name.localeCompare(b.name),
  );
  const counts: StageCounts = {};
  let total = 0;
  for (const pool of selected ? [selected] : ranked) {
    for (const [stage, n] of Object.entries(pool.stage_counts)) {
      counts[stage as Stage] = (counts[stage as Stage] ?? 0) + n;
      total += n;
    }
  }
  return (
    <Card>
      <CardHeader className="flex-row items-center justify-between">
        <CardTitle icon={<Filter aria-hidden />}>{t("pipeline")}</CardTitle>
        <Link
          href="/reports?kind=pools"
          className={cn(buttonVariants({ variant: "link", size: "sm" }))}
        >
          {t("funnel")}
        </Link>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <div className="work-toolbar">
          <label className="text-muted text-xs">
            {fa ? "مجموعه استعداد" : "Talent pool"}
            <select
              value={selected?.id ?? ""}
              onChange={(event) => setFocus(event.target.value)}
              className="bg-surface text-fg border-line mt-1 block w-full rounded-lg border p-2 text-sm"
            >
              <option value="">{fa ? "همهٔ مجموعه‌ها" : "All pools"}</option>
              {pools.data?.map((pool) => (
                <option key={pool.id} value={pool.id}>
                  {pool.name}
                </option>
              ))}
            </select>
          </label>
          {selected ? (
            <Link href={`/pools/${selected.id}`} className="text-accent text-sm">
              {fa ? "مشاهدهٔ اعضا" : "View members"} <ArrowLeft className="size-4 ltr:rotate-180" />
            </Link>
          ) : (
            <p className="text-muted text-xs">{t("pipelineHint")}</p>
          )}
        </div>
        {pools.isLoading ? <Skeleton className="h-12" /> : null}
        {!pools.isLoading && total ? <StageSummary counts={counts} total={total} /> : null}
        {!selected && ranked.length > 0 ? (
          <section className="border-line mt-2 border-t pt-3">
            <div className="work-toolbar">
              <SectionTitle as="h3" className="text-sm font-semibold">
                {fa ? "مقایسهٔ مجموعه‌ها" : "Compare pools"}
              </SectionTitle>
              <select
                aria-label={fa ? "مرحلهٔ ارتباط" : "Engagement stage"}
                className="bg-surface text-fg border-line rounded-lg border p-2 text-sm"
                value={stage}
                onChange={(event) => setStage(event.target.value as Stage)}
              >
                {STAGES.map((item) => (
                  <option key={item} value={item}>
                    {label(item)}
                  </option>
                ))}
              </select>
            </div>
            <ol className="max-h-64 overflow-y-auto" aria-live="polite">
              {ranked.map((pool) => {
                const value = pool.stage_counts[stage] ?? 0;
                return (
                  <li key={pool.id}>
                    <button
                      type="button"
                      onClick={() => setFocus(pool.id)}
                      className="hover:bg-surface-2 flex w-full items-center gap-3 rounded-lg p-2 text-sm"
                    >
                      <span className="min-w-0 flex-1 truncate text-start">{pool.name}</span>
                      <meter
                        className="w-1/3"
                        min={0}
                        max={pool.member_count || 1}
                        value={value}
                        aria-label={label(stage)}
                      />
                      <bdi>
                        {fmt.n(value)} / {fmt.n(pool.member_count)}
                      </bdi>
                      <ArrowLeft className="size-4 ltr:rotate-180" aria-hidden />
                    </button>
                  </li>
                );
              })}
            </ol>
          </section>
        ) : null}
        {pools.isError ? (
          <Button onClick={() => void pools.refetch()}>{fa ? "تلاش دوباره" : "Retry"}</Button>
        ) : null}
        {!pools.isLoading && !pools.isError && !total ? (
          <p className="text-muted text-sm">{t("noPipeline")}</p>
        ) : null}
      </CardContent>
    </Card>
  );
}

function Kpis() {
  const t = useTranslations("home.kpi");
  const locale = useLocale();
  const f = useFormat();
  const { atLeast } = useSession();
  const recruiter = atLeast("recruiter");
  const summary = useQuery({
    queryKey: ["compliance", "summary"],
    enabled: recruiter,
    queryFn: async () => (await api.GET("/v1/compliance/summary")).data as Record<string, unknown>,
  });
  const interested = useQuery({
    queryKey: ["inbox", "interested-count", interestedCount],
    enabled: recruiter,
    retry: false,
    queryFn: async () =>
      fullCount((await api.GET("/v1/inbox", { params: { query: interestedCount } })).data),
  });
  const running = useQuery({
    queryKey: ["campaigns", "running", runningCount],
    enabled: recruiter,
    retry: false,
    queryFn: async () =>
      fullCount((await api.GET("/v1/campaigns", { params: { query: runningCount } })).data),
  });
  const s = (summary.isError ? undefined : summary.data) as
    | {
        records?: number;
        provenance_coverage?: number;
        contactability?: Record<string, Record<string, number>>;
      }
    | undefined;
  const email = s?.contactability?.email ?? {};
  const emailTotal = Object.values(email).reduce((a, b) => a + b, 0);
  const allowed = email.allowed ?? 0;
  if (summary.isLoading || interested.isLoading || running.isLoading) {
    return (
      <div className="work-metrics">
        {[0, 1, 2, 3].map((i) => (
          <Skeleton key={i} className="rounded-card h-32" />
        ))}
      </div>
    );
  }
  const waiting = interested.isError ? undefined : interested.data;
  const active = running.isError ? undefined : running.data;
  const fetching = summary.isFetching || interested.isFetching || running.isFetching;
  const missing = !s || waiting == null || active == null;
  return (
    <div className="flex flex-col gap-4">
      {recruiter && s && waiting != null && active != null && !fetching ? (
        <AiInsight
          endpoint="/api/v1/ai"
          product="ahanroba"
          surface="home"
          task="suggest"
          locale={locale === "fa" ? "fa" : "en"}
          heading={
            locale === "fa" ? "برداشت هوش مصنوعی از بانک استعداد" : "AI read of your talent bank"
          }
          title={locale === "fa" ? "وضعیت ارتباط با افراد" : "Contact readiness"}
          instruction="These are a recruiter's talent bank and outreach numbers. Say what needs attention first and the next step. Counts only."
          context={
            locale === "fa"
              ? {
                  "تعداد افراد": f.n(s.records ?? 0),
                  "سهم افراد با منبع مشخص":
                    (s.records ?? 0) > 0 ? f.pct(s.provenance_coverage ?? 0) : null,
                  "تعداد افراد مجاز برای تماس ایمیلی": f.n(allowed),
                  "پاسخ‌های علاقه‌مند در انتظار پیگیری": f.n(waiting),
                  "کمپین‌های فعال": f.n(active),
                }
              : {
                  records_in_the_bank: s.records ?? 0,
                  share_with_a_known_source: s.provenance_coverage ?? null,
                  people_we_may_email: allowed,
                  people_with_an_email: emailTotal,
                  interested_replies_waiting_for_an_answer: waiting,
                  campaigns_running: active,
                }
          }
        />
      ) : null}
      <div className="work-metrics">
        <Stat
          label={t("records")}
          value={s ? f.n(s.records ?? 0) : "—"}
          hint={
            s && s.provenance_coverage != null
              ? t("provenance", { value: f.pct(s.provenance_coverage) })
              : undefined
          }
          accent="sky"
        />
        <Stat
          label={t("contactable")}
          value={s ? f.pct(emailTotal ? allowed / emailTotal : 0) : "—"}
          hint={s ? `${f.n(allowed)} / ${f.n(emailTotal)}` : undefined}
          accent="success"
        />
        <Stat
          label={t("interested")}
          value={waiting == null ? "—" : f.n(waiting)}
          accent="violet"
        />
        <Stat label={t("campaigns")} value={active == null ? "—" : f.n(active)} accent="copper" />
      </div>
      {missing ? (
        <div
          role="status"
          className="text-muted flex flex-wrap items-center justify-between gap-2 text-sm"
        >
          {t("countsUnavailable")}
          <Button
            variant="outline"
            className="min-h-11"
            disabled={fetching}
            onClick={() => {
              if (!s) void summary.refetch();
              if (waiting == null) void interested.refetch();
              if (active == null) void running.refetch();
            }}
          >
            {t("retryCounts")}
          </Button>
        </div>
      ) : null}
    </div>
  );
}

function FollowUps() {
  const fa = useLocale() === "fa";
  const kinds = useTranslations("tasks");
  const data = {
    late: useQueueSearch<Schemas["TaskOut"]>("late"),
    today: useQueueSearch<Schemas["TaskOut"]>("today"),
    renew: useQueueSearch<Schemas["TalentSummary"]>("renew"),
    blocked: useQueueSearch<Schemas["TalentSummary"]>("blocked"),
  };
  if (Object.values(data).every((group) => group.loading)) return <Skeleton className="h-28" />;
  const tasks = (key: "late" | "today", label: string) => ({
    code: key,
    label,
    action: fa ? "باز کردن" : "Open",
    dateLabel: fa ? "سررسید" : "Due",
    placeholder: fa ? "عنوان کار، نام کارجو یا نوع پیگیری" : "Find a task, candidate or task type",
    remote: data[key],
    partial: Boolean(data[key].more || data[key].back || data[key].phrase),
    unavailable: data[key].loading || data[key].error,
    items: (data?.[key]?.items ?? []).map((item) => ({
      href: item.talent_id ? "/talent/" + item.talent_id : "/tasks",
      title: item.title,
      detail: item.talent_name || (fa ? "کارهای من" : "My tasks"),
      date: item.due_at,
      criteria: {
        [fa ? "نوع کار" : "Task type"]: [
          kinds.has(`kind.${item.kind}`) ? kinds(`kind.${item.kind}`) : item.kind,
        ],
        [fa ? "ارتباط با پرونده" : "Profile link"]: [
          item.talent_id ? (fa ? "دارای پرونده" : "Linked") : fa ? "بدون پرونده" : "Unlinked",
        ],
      },
    })),
  });
  const permissions = (key: "renew" | "blocked", label: string) => ({
    code: key,
    label,
    action: fa ? "پرونده" : "Profile",
    dateLabel: fa ? "آخرین تعامل" : "Last contact",
    placeholder: fa ? "جست‌وجوی کارجو، مهارت یا شهر" : "Search name, skill or city",
    remote: data[key],
    partial: Boolean(data[key].more || data[key].back || data[key].phrase),
    unavailable: data[key].loading || data[key].error,
    items: (data?.[key]?.items ?? []).map((item) => ({
      href: "/talent/" + item.id,
      title: item.display_name || item.name_fa || item.name_en || (fa ? "کارجو" : "Candidate"),
      date: item.last_interaction_at,
      searchTerms: [item.headline || "", ...(item.skills ?? [])],
      criteria: {
        [fa ? "شهر" : "City"]: [item.city_label || item.city || (fa ? "نامشخص" : "Unknown")],
        [fa ? "دورکاری" : "Remote work"]: [
          item.remote_ok == null
            ? fa
              ? "نامشخص"
              : "Unknown"
            : item.remote_ok
              ? fa
                ? "موافق"
                : "Yes"
              : fa
                ? "مخالف"
                : "No",
        ],
        [fa ? "سابقهٔ تماس" : "Contact history"]: [
          item.last_interaction_at
            ? fa
              ? "دارای تعامل"
              : "Prior contact"
            : fa
              ? "بدون تعامل"
              : "No prior contact",
        ],
        [fa ? "مهارت" : "Skill"]: item.skills ?? [],
      },
      detail:
        key === "blocked"
          ? fa
            ? "محدودیت تماس را رعایت کنید"
            : "Respect channel restrictions"
          : fa
            ? "فقط بررسی مجوز تماس"
            : "Review permission before any outreach",
    })),
  });
  return (
    <DailyActions
      heading={fa ? "پیگیری امروز و مجوز تماس" : "Follow-ups and contact permissions"}
      groups={[
        tasks("late", fa ? "عقب‌افتاده" : "Overdue"),
        tasks("today", fa ? "امروز" : "Due today"),
        permissions("renew", fa ? "تجدید مجوز" : "Renew permission"),
        permissions("blocked", fa ? "محدودیت تماس" : "Blocked channels"),
      ]}
    />
  );
}

function MyTasks() {
  const t = useTranslations("home");
  const f = useFormat();
  const { user } = useSession();
  const { data, isLoading } = useQuery({
    queryKey: ["tasks", "mine-open"],
    queryFn: async () =>
      (
        await api.GET("/v1/tasks", {
          params: { query: { assignee: user.sub, status: "open", limit: 6 } },
        })
      ).data,
  });
  return (
    <Card>
      <CardHeader className="flex-row items-center justify-between">
        <CardTitle icon={<ListChecks aria-hidden />}>{t("tasks")}</CardTitle>
        <Link href="/tasks" className={cn(buttonVariants({ variant: "link", size: "sm" }))}>
          {t("seeAll")}
        </Link>
      </CardHeader>
      <CardContent>
        {isLoading ? <Skeleton className="h-24" /> : null}
        {data && data.items.length === 0 ? (
          <p className="text-muted py-6 text-center text-sm">{t("noTasks")}</p>
        ) : null}
        <ul className="divide-line flex flex-col divide-y">
          {data?.items.map((task: Schemas["TaskOut"]) => (
            <li key={task.id} className="flex items-center justify-between gap-3 py-3">
              <div className="flex min-w-0 flex-col">
                <span className="truncate text-sm font-medium">{task.title}</span>
                {task.talent_id ? (
                  <Link
                    href={`/talent/${task.talent_id}`}
                    className="text-accent truncate text-xs hover:underline"
                  >
                    {task.talent_name ?? task.talent_id}
                  </Link>
                ) : null}
              </div>
              {task.due_at ? (
                <Badge tone={task.overdue ? "danger" : "neutral"}>
                  {task.overdue ? t("overdue") : f.ago(task.due_at)}
                </Badge>
              ) : null}
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}

function Activity() {
  const t = useTranslations("home");
  const f = useFormat();
  const { atLeast } = useSession();
  const imports = useQuery({
    queryKey: ["imports", "latest"],
    enabled: atLeast("recruiter"),
    queryFn: async () => (await api.GET("/v1/imports", { params: { query: { limit: 3 } } })).data,
  });
  const missions = useQuery({
    queryKey: ["missions", "latest"],
    enabled: atLeast("recruiter"),
    queryFn: async () => (await api.GET("/v1/missions", { params: { query: { limit: 3 } } })).data,
  });
  const ti = useTranslations("imports.status");
  const tm = useTranslations("missions.status");
  return (
    <Card>
      <CardHeader>
        <CardTitle icon={<History aria-hidden />}>{t("activity")}</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-5">
        <div className="flex flex-col gap-3">
          <p className="text-muted text-xs font-medium">{t("imports")}</p>
          {imports.data?.items.length === 0 ? (
            <p className="text-muted text-sm">{t("noImports")}</p>
          ) : null}
          {imports.data?.items.map((b: Schemas["ImportOut"]) => {
            const total = Number(b.progress?.items_total ?? b.stats?.rows_total ?? 0);
            const done = Number(b.progress?.items_done ?? 0);
            return (
              <Link
                key={b.id}
                href={`/imports/${b.id}`}
                className="rounded-control hover:bg-accent-soft flex flex-col gap-1.5 p-2 transition"
              >
                <span className="flex items-center justify-between gap-2 text-sm">
                  <span className="flex items-center gap-2 truncate font-medium">
                    <FolderInput className="text-muted size-4" aria-hidden />
                    {b.name ?? b.id}
                  </span>
                  <Badge
                    tone={
                      b.status === "committed"
                        ? "success"
                        : b.status === "failed"
                          ? "danger"
                          : "sky"
                    }
                  >
                    {ti.has(b.status) ? ti(b.status) : b.status}
                  </Badge>
                </span>
                {b.status === "processing" && total ? <Progress value={done} max={total} /> : null}
                <span className="text-muted text-xs">{f.ago(b.created_at)}</span>
              </Link>
            );
          })}
        </div>
        <div className="flex flex-col gap-3">
          <p className="text-muted text-xs font-medium">{t("missions")}</p>
          {missions.data?.items.length === 0 ? (
            <p className="text-muted text-sm">{t("noMissions")}</p>
          ) : null}
          {missions.data?.items.map((m: Schemas["MissionOut"]) => (
            <Link
              key={m.id}
              href={`/missions/${m.id}`}
              className="rounded-control hover:bg-accent-soft flex items-center justify-between gap-2 p-2 text-sm transition"
            >
              <span className="flex items-center gap-2 truncate font-medium">
                <Bot className="text-violet size-4" aria-hidden />
                {m.title}
              </span>
              <Badge
                tone={
                  m.status === "shortlist_ready"
                    ? "success"
                    : m.status === "paused"
                      ? "copper"
                      : "violet"
                }
              >
                {tm.has(m.status) ? tm(m.status) : m.status}
              </Badge>
            </Link>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}

function Health() {
  const t = useTranslations("home");
  const { atLeast } = useSession();
  const { data } = useQuery({
    queryKey: ["compliance", "summary"],
    enabled: atLeast("recruiter"),
    queryFn: async () => (await api.GET("/v1/compliance/summary")).data as Record<string, unknown>,
  });
  const s = (data ?? {}) as { unknown_basis?: number; near_retention?: number; dsr_open?: number };
  const rows = [
    { key: "unknownBasis", count: s.unknown_basis ?? 0, href: "/compliance?tab=unknown" },
    { key: "nearRetention", count: s.near_retention ?? 0, href: "/compliance?tab=retention" },
    { key: "dsrOpen", count: s.dsr_open ?? 0, href: "/compliance?tab=dsr" },
  ];
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <ShieldAlert className="text-copper size-4" aria-hidden />
          {t("health")}
        </CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-2">
        {rows.map((row) => (
          <div
            key={row.key}
            className="rounded-control bg-surface-2 flex items-center justify-between gap-3 px-3 py-2.5 text-sm"
          >
            <span className={cn(row.count ? "text-fg" : "text-muted")}>
              {t(row.key, { count: row.count })}
            </span>
            {row.count ? (
              <Link href={row.href} className={cn(buttonVariants({ variant: "soft", size: "sm" }))}>
                {t("review")}
              </Link>
            ) : null}
          </div>
        ))}
      </CardContent>
    </Card>
  );
}

export function HomePage({ copilot = null }: { copilot?: string | null }) {
  const t = useTranslations("home");
  const { user, org, atLeast } = useSession();
  const locale = useLocale();
  const shared = useQuery({
    queryKey: ["shared-org", org?.id, user.sub],
    enabled: Boolean(copilot && org && atLeast("recruiter")),
    queryFn: async () => (await api.GET("/v1/me")).data,
    retry: false,
  });
  const first = (locale === "fa" ? user.name : user.name_en || user.name).split(" ")[0];
  return (
    <div className="flex flex-col gap-6">
      <section className="workspace-intro">
        <div className="flex flex-col gap-5">
          <div className="flex flex-col gap-1">
            <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">
              {t("greeting", { name: first ?? "" })}
            </h1>
            <p className="text-muted">
              {t("subtitle", {
                org: org ? (locale === "fa" ? org.name : org.name_en || org.name) : "",
              })}
            </p>
          </div>
          {atLeast("recruiter") ? <Ask /> : null}
          {atLeast("recruiter") ? (
            <div className="flex flex-wrap gap-2">
              <Link
                href="/imports/new"
                className={buttonVariants({ variant: "outline", size: "sm" })}
              >
                <FolderInput aria-hidden />
                {t("quick.import")}
              </Link>
              <Link
                href="/missions/new"
                className={buttonVariants({ variant: "outline", size: "sm" })}
              >
                <Bot aria-hidden />
                {t("quick.mission")}
              </Link>
              <Link
                href="/campaigns/new"
                className={buttonVariants({ variant: "outline", size: "sm" })}
              >
                <Megaphone aria-hidden />
                {t("quick.campaign")}
              </Link>
            </div>
          ) : null}
        </div>
        <ProductScene />
      </section>
      {atLeast("recruiter") && shared.data && shared.data.org_id === org?.id && (
        <CopilotWorkflows endpoint={copilot} org={shared.data.shared_org_id} locale={locale} />
      )}
      {atLeast("recruiter") ? <Kpis /> : null}
      {atLeast("recruiter") ? <FollowUps /> : null}
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="flex flex-col gap-6 lg:col-span-2">
          {atLeast("recruiter") ? <Pipeline /> : null}
          <MyTasks />
        </div>
        <div className="flex flex-col gap-6">{atLeast("recruiter") ? <Health /> : null}</div>
      </div>
      {atLeast("recruiter") ? <Activity /> : null}
    </div>
  );
}
