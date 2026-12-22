"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { EmptyState, ErrorState, Skeleton, Stat } from "@resana/ui/feedback";
import { Field } from "@resana/ui/field";
import { Segmented, SegmentedItem } from "@resana/ui/segmented";
import { Table, Td, Th, THead, Tr } from "@resana/ui/table";
import { useQuery } from "@tanstack/react-query";
import { Database, Filter, Layers, Leaf, Megaphone, RotateCcw, Users } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { DateField } from "@/components/date-field";
import { StatusBadge } from "@/components/data/status-badge";
import { PageHeader } from "@/components/page-header";
import { useSession } from "@/components/shell/session-context";
import { Link } from "@/i18n/navigation";
import { getJson, qs } from "@/lib/api/client";
import { useFormat } from "@/lib/format";

import { type FreshnessData, FreshnessReport } from "./freshness";

const KINDS = ["campaigns", "sources", "pools", "team", "freshness"] as const;
type Kind = (typeof KINDS)[number];
type CampaignRow = {
  campaign_id: string;
  name: string;
  status: string;
  goal: string;
  sent: number;
  delivered: number;
  bounced: number;
  replied: number;
  positive: number;
  unsubscribed: number;
  reply_rate: number;
  channels: Record<string, number>;
};
type SourceRow = { source: string; records: number; positive_replies: number };
type TeamRow = {
  user_id: string;
  name: string | null;
  role: string | null;
  actions: number;
  campaigns: number;
  records_added: number;
  overdue_tasks: number;
  avg_hours_to_interested: number | null;
};
type Funnel = {
  added: number;
  contacted: number;
  replied: number;
  interested: number;
  handed_off: number;
  not_a_fit: number;
  reply_rate: number | null;
  interest_rate: number | null;
  handoff_rate: number | null;
  median_days_to_reply: number | null;
  median_days_to_interested: number | null;
};
type PoolRow = Funnel & { pool_id: string; name: string };
type Report<T> = {
  kind: Exclude<Kind, "freshness">;
  from: string;
  to: string;
  items: T[];
  totals?: Funnel;
};

function daysAgo(n: number): string {
  const d = new Date();
  d.setDate(d.getDate() - n);
  return d.toISOString().slice(0, 10);
}

function Bar({
  value,
  max,
  tone = "bg-flow rtl:bg-flow-rtl",
}: {
  value: number;
  max: number;
  tone?: string;
}) {
  return (
    <div className="bg-surface-2 h-1.5 w-full min-w-16 overflow-hidden rounded-full" aria-hidden>
      <div
        className={`h-full rounded-full ${tone}`}
        style={{ width: `${max ? (value / max) * 100 : 0}%` }}
      />
    </div>
  );
}

function CampaignsReport({ items }: { items: CampaignRow[] }) {
  const t = useTranslations("reports");
  const tg = useTranslations("campaigns.goal");
  const f = useFormat();
  const totals = items.reduce(
    (acc, r) => ({
      sent: acc.sent + r.sent,
      delivered: acc.delivered + r.delivered,
      replied: acc.replied + r.replied,
      positive: acc.positive + r.positive,
      unsubscribed: acc.unsubscribed + r.unsubscribed,
    }),
    { sent: 0, delivered: 0, replied: 0, positive: 0, unsubscribed: 0 },
  );
  const max = Math.max(1, ...items.map((r) => r.sent));
  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-2 gap-3 xl:grid-cols-5">
        <Stat label={t("metrics.sent")} value={f.n(totals.sent)} accent="sky" />
        <Stat
          label={t("metrics.delivered")}
          value={f.n(totals.delivered)}
          hint={totals.sent ? f.pct(totals.delivered / totals.sent) : undefined}
        />
        <Stat
          label={t("metrics.replied")}
          value={f.n(totals.replied)}
          hint={totals.delivered ? f.pct(totals.replied / totals.delivered, 1) : undefined}
          accent="violet"
        />
        <Stat label={t("metrics.positive")} value={f.n(totals.positive)} accent="success" />
        <Stat
          label={t("metrics.unsubscribed")}
          value={f.n(totals.unsubscribed)}
          hint={totals.delivered ? f.pct(totals.unsubscribed / totals.delivered, 1) : undefined}
          accent="copper"
        />
      </div>
      <Card className="overflow-x-auto p-0">
        <Table aria-label={t("kinds.campaigns")}>
          <THead>
            <tr>
              <Th>{t("columns.campaign")}</Th>
              <Th>{t("metrics.sent")}</Th>
              <Th>{t("metrics.delivered")}</Th>
              <Th>{t("metrics.replied")}</Th>
              <Th>{t("metrics.positive")}</Th>
              <Th>{t("metrics.unsubscribed")}</Th>
              <Th>{t("metrics.replyRate")}</Th>
            </tr>
          </THead>
          <tbody>
            {items.map((r) => (
              <Tr key={r.campaign_id}>
                <Td>
                  <Link
                    href={`/campaigns/${r.campaign_id}`}
                    className="hover:text-accent font-medium hover:underline"
                  >
                    {r.name}
                  </Link>
                  <span className="mt-1 flex items-center gap-1.5">
                    <StatusBadge status={r.status} namespace="campaigns.status" />
                    <Badge tone="violet">{tg.has(r.goal) ? tg(r.goal) : r.goal}</Badge>
                  </span>
                </Td>
                <Td>
                  <span className="num block">{f.n(r.sent)}</span>
                  <Bar value={r.sent} max={max} />
                </Td>
                <Td className="num">{f.n(r.delivered)}</Td>
                <Td className="num">{f.n(r.replied)}</Td>
                <Td className="num text-success-700 dark:text-success-300 font-bold">
                  {f.n(r.positive)}
                </Td>
                <Td className="num">{f.n(r.unsubscribed)}</Td>
                <Td className="num">{f.pct(r.reply_rate, 1)}</Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      </Card>
    </div>
  );
}

function SourcesReport({ items }: { items: SourceRow[] }) {
  const t = useTranslations("reports");
  const tsrc = useTranslations("source");
  const f = useFormat();
  const maxRecords = Math.max(1, ...items.map((r) => r.records));
  const maxPositive = Math.max(1, ...items.map((r) => r.positive_replies));
  return (
    <Card>
      <CardHeader>
        <CardTitle icon={<Database aria-hidden />}>{t("sourcesTitle")}</CardTitle>
        <p className="text-muted text-sm">{t("sourcesHint")}</p>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {items.map((r) => (
          <div key={r.source} className="grid items-center gap-2 sm:grid-cols-[10rem_1fr_1fr]">
            <span className="font-medium">{tsrc.has(r.source) ? tsrc(r.source) : r.source}</span>
            <span className="flex items-center gap-2 text-xs">
              <span className="num text-muted w-14 shrink-0">{f.n(r.records)}</span>
              <Bar value={r.records} max={maxRecords} tone="bg-sky" />
            </span>
            <span className="flex items-center gap-2 text-xs">
              <span className="num text-muted w-14 shrink-0">{f.n(r.positive_replies)}</span>
              <Bar value={r.positive_replies} max={maxPositive} tone="bg-success" />
            </span>
          </div>
        ))}
        <p className="text-muted flex gap-4 text-xs">
          <span className="flex items-center gap-1.5">
            <span aria-hidden className="bg-sky size-2.5 rounded-full" />
            {t("metrics.records")}
          </span>
          <span className="flex items-center gap-1.5">
            <span aria-hidden className="bg-success size-2.5 rounded-full" />
            {t("metrics.positive")}
          </span>
        </p>
      </CardContent>
    </Card>
  );
}

const STEPS = [
  { key: "added", tone: "bg-ink-400/35 text-fg" },
  { key: "contacted", tone: "bg-sky-700 text-white" },
  { key: "replied", tone: "bg-violet-700 text-white" },
  { key: "interested", tone: "bg-success-700 text-white" },
  { key: "handed_off", tone: "bg-flow rtl:bg-flow-rtl text-white" },
] as const;

function PoolsReport({ items, totals }: { items: PoolRow[]; totals: Funnel }) {
  const t = useTranslations("reports");
  const ts = useTranslations("pools.stages");
  const f = useFormat();
  const max = Math.max(1, ...STEPS.map((s) => totals[s.key]));
  const days = (v: number | null) => (v == null ? "—" : t("days", { value: f.n(v) }));
  return (
    <div className="flex flex-col gap-4">
      <Card>
        <CardHeader>
          <CardTitle icon={<Filter aria-hidden />}>{t("funnelTitle")}</CardTitle>
          <p className="text-muted text-sm">{t("funnelHint")}</p>
        </CardHeader>
        <CardContent>
          <ol className="flex flex-col gap-3">
            {STEPS.map((step, i) => {
              const value = totals[step.key];
              const previous = i > 1 ? STEPS[i - 1] : undefined;
              const before = previous ? totals[previous.key] : 0;
              return (
                <li
                  key={step.key}
                  className="grid items-center gap-x-4 gap-y-1 sm:grid-cols-[10rem_1fr_9rem]"
                >
                  <span className="text-sm font-medium">
                    {step.key === "added" ? t("addedStep") : ts(step.key)}
                  </span>
                  <span className="bg-surface-2/60 flex h-9 justify-center rounded-full">
                    <span
                      className={`flex h-full min-w-9 items-center justify-center rounded-full transition-[width] ${step.tone}`}
                      style={{ width: `${(value / max) * 100}%` }}
                    >
                      <span className="num text-sm font-bold">{f.n(value)}</span>
                    </span>
                  </span>
                  <span className="text-muted text-xs whitespace-nowrap sm:text-end">
                    {before ? t("ofPrevious", { pct: f.pct(value / before) }) : null}
                  </span>
                </li>
              );
            })}
          </ol>
        </CardContent>
      </Card>
      <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        <Stat
          label={t("metrics.replyRate")}
          value={totals.reply_rate == null ? "—" : f.pct(totals.reply_rate)}
          accent="violet"
        />
        <Stat
          label={t("metrics.interestRate")}
          value={totals.interest_rate == null ? "—" : f.pct(totals.interest_rate)}
          accent="success"
        />
        <Stat
          label={t("metrics.daysToReply")}
          value={days(totals.median_days_to_reply)}
          hint={
            totals.median_days_to_interested == null
              ? undefined
              : t("toInterested", { value: days(totals.median_days_to_interested) })
          }
          accent="sky"
        />
        <Stat label={t("metrics.notAFit")} value={f.n(totals.not_a_fit)} accent="copper" />
      </div>
      <Card className="overflow-x-auto p-0">
        <Table aria-label={t("kinds.pools")}>
          <THead>
            <tr>
              <Th>{t("columns.pool")}</Th>
              <Th>{t("addedStep")}</Th>
              <Th>{ts("contacted")}</Th>
              <Th>{ts("replied")}</Th>
              <Th>{ts("interested")}</Th>
              <Th>{ts("handed_off")}</Th>
              <Th>{t("metrics.notAFit")}</Th>
              <Th>{t("metrics.replyRate")}</Th>
              <Th>{t("metrics.daysToReply")}</Th>
            </tr>
          </THead>
          <tbody>
            {items.map((r) => (
              <Tr key={r.pool_id}>
                <Td>
                  <Link
                    href={`/pools/${r.pool_id}`}
                    className="hover:text-accent font-medium hover:underline"
                  >
                    {r.name}
                  </Link>
                </Td>
                <Td className="num">{f.n(r.added)}</Td>
                <Td className="num">{f.n(r.contacted)}</Td>
                <Td className="num">{f.n(r.replied)}</Td>
                <Td className="num text-success-700 dark:text-success-300 font-bold">
                  {f.n(r.interested)}
                </Td>
                <Td className="num">{f.n(r.handed_off)}</Td>
                <Td className="num">{f.n(r.not_a_fit)}</Td>
                <Td className="num">{r.reply_rate == null ? "—" : f.pct(r.reply_rate)}</Td>
                <Td className="num">{days(r.median_days_to_reply)}</Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      </Card>
    </div>
  );
}

function TeamReport({ items }: { items: TeamRow[] }) {
  const t = useTranslations("reports");
  const tr = useTranslations("shell.role");
  const f = useFormat();
  return (
    <Card className="overflow-x-auto p-0">
      <Table aria-label={t("kinds.team")}>
        <THead>
          <tr>
            <Th>{t("columns.member")}</Th>
            <Th>{t("metrics.actions")}</Th>
            <Th>{t("metrics.campaigns")}</Th>
            <Th>{t("metrics.recordsAdded")}</Th>
            <Th>{t("metrics.overdueTasks")}</Th>
            <Th>{t("metrics.hoursToInterested")}</Th>
          </tr>
        </THead>
        <tbody>
          {items.map((r) => (
            <Tr key={r.user_id}>
              <Td>
                <span className="font-medium">{r.name ?? r.user_id}</span>
                {r.role ? (
                  <span className="text-muted block text-xs">
                    {tr.has(r.role) ? tr(r.role) : r.role}
                  </span>
                ) : null}
              </Td>
              <Td className="num">{f.n(r.actions)}</Td>
              <Td className="num">{f.n(r.campaigns)}</Td>
              <Td className="num">{f.n(r.records_added)}</Td>
              <Td className={r.overdue_tasks ? "num text-danger font-bold" : "num"}>
                {f.n(r.overdue_tasks)}
              </Td>
              <Td className="num">
                {r.avg_hours_to_interested != null
                  ? t("hours", { value: f.n(r.avg_hours_to_interested) })
                  : "—"}
              </Td>
            </Tr>
          ))}
        </tbody>
      </Table>
    </Card>
  );
}

export function ReportsPage() {
  const t = useTranslations("reports");
  const tc = useTranslations("common");
  const f = useFormat();
  const { atLeast } = useSession();
  const requested = useSearchParams().get("kind");
  const [kind, setKind] = useState<Kind>(
    KINDS.includes(requested as Kind) ? (requested as Kind) : "campaigns",
  );
  const [from, setFrom] = useState(daysAgo(90));
  const [to, setTo] = useState(daysAgo(0));
  const snapshot = kind === "freshness";
  const range = {
    from: from ? new Date(`${from}T00:00:00`).toISOString() : undefined,
    to: to ? new Date(`${to}T23:59:59`).toISOString() : undefined,
  };
  const report = useQuery({
    queryKey: ["report", kind, snapshot ? null : range],
    queryFn: async () =>
      (
        await getJson<Report<CampaignRow | SourceRow | TeamRow | PoolRow> | FreshnessData>(
          `/v1/reports/${kind}${snapshot ? "" : qs(range)}`,
        )
      ).data,
  });
  const freshness = report.data?.kind === "freshness" ? report.data : undefined;
  const period = report.data && report.data.kind !== "freshness" ? report.data : undefined;
  const items = period?.items ?? [];
  const empty = snapshot ? freshness?.total === 0 : items.length === 0;
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
        <Segmented aria-label={t("title")} value={kind} onValueChange={(v) => setKind(v as Kind)}>
          <SegmentedItem value="campaigns">
            <Megaphone aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em]" />
            {t("kinds.campaigns")}
          </SegmentedItem>
          <SegmentedItem value="sources">
            <Database aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em]" />
            {t("kinds.sources")}
          </SegmentedItem>
          <SegmentedItem value="pools">
            <Layers aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em]" />
            {t("kinds.pools")}
          </SegmentedItem>
          <SegmentedItem value="team">
            <Users aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em]" />
            {t("kinds.team")}
          </SegmentedItem>
          <SegmentedItem value="freshness">
            <Leaf aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em]" />
            {t("kinds.freshness")}
          </SegmentedItem>
        </Segmented>
        {snapshot ? (
          <p className="text-muted flex h-9 items-center text-sm">
            {freshness ? t("freshness.asOf", { when: f.date(freshness.as_of, true) }) : null}
          </p>
        ) : (
          <div className="flex items-end gap-2">
            <Field label={t("from")} htmlFor="rep-from">
              <DateField id="rep-from" value={from} max={to} onChange={setFrom} />
            </Field>
            <Field label={t("to")} htmlFor="rep-to">
              <DateField id="rep-to" value={to} min={from} onChange={setTo} />
            </Field>
          </div>
        )}
      </div>
      {report.isLoading ? <Skeleton className="rounded-card h-72" /> : null}
      {report.isError ? (
        <ErrorState
          title={t("loadError")}
          action={
            <Button onClick={() => report.refetch()}>
              <RotateCcw aria-hidden />
              {tc("retry")}
            </Button>
          }
        />
      ) : null}
      {!report.isLoading && !report.isError && empty ? (
        <EmptyState
          art="chart"
          title={snapshot ? t("freshness.empty") : t("empty")}
          description={snapshot ? t("freshness.emptyBody") : t("emptyBody")}
        />
      ) : null}
      {items.length && kind === "campaigns" ? (
        <CampaignsReport items={items as CampaignRow[]} />
      ) : null}
      {items.length && kind === "sources" ? <SourcesReport items={items as SourceRow[]} /> : null}
      {items.length && kind === "team" ? <TeamReport items={items as TeamRow[]} /> : null}
      {items.length && kind === "pools" && period?.totals ? (
        <PoolsReport items={items as PoolRow[]} totals={period.totals} />
      ) : null}
      {snapshot && freshness && freshness.total > 0 ? (
        <FreshnessReport data={freshness} canOpen={atLeast("recruiter")} />
      ) : null}
    </>
  );
}
