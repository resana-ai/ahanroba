"use client";

import { Badge } from "@resana/ui/badge";
import { Button, buttonVariants } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { EmptyState, ErrorState, Skeleton, Stat } from "@resana/ui/feedback";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@resana/ui/menu";
import { Table, Td, Th, THead, Tr } from "@resana/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@resana/ui/tabs";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  Ban,
  ChartColumn,
  Copy,
  Eye,
  Hourglass,
  ListChecks,
  Mail,
  Megaphone,
  MoreHorizontal,
  Pause,
  Play,
  Rocket,
  RotateCcw,
  UserMinus,
  Users,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";

import { Confirm } from "@/components/data/confirm";
import { LoadMore } from "@/components/data/load-more";
import { StatusBadge } from "@/components/data/status-badge";
import { useSession } from "@/components/shell/session-context";
import { Link, useRouter } from "@/i18n/navigation";
import { ApiError, getJson, qs, type Schemas, sendJson } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useMemberName } from "@/lib/members";
import { type Page, usePaged } from "@/lib/paged";
import { useAction } from "@/lib/use-api";

import { LaunchDialog } from "./launch-dialog";
import { PreviewPanel } from "./preview-panel";
import { StepsEditor } from "./steps-editor";

type Campaign = Schemas["CampaignOut"];
type Enrollment = Schemas["EnrollmentOut"];
type Stats = Schemas["CampaignStats"];

function Bars({ data, keys }: { data: Record<string, number>; keys: readonly string[] }) {
  const t = useTranslations("campaigns.stats");
  const f = useFormat();
  const max = Math.max(1, ...keys.map((k) => data[k] ?? 0));
  return (
    <div className="flex flex-col gap-2">
      {keys.map((k) => (
        <div key={k} className="grid grid-cols-[7rem_1fr_3rem] items-center gap-2 text-sm">
          <span className="text-muted">{t(`key.${k}`)}</span>
          <div className="bg-surface-2 h-2 overflow-hidden rounded-full" aria-hidden>
            <div
              className="bg-flow rtl:bg-flow-rtl h-full rounded-full"
              style={{ width: `${((data[k] ?? 0) / max) * 100}%` }}
            />
          </div>
          <span className="num text-end font-bold">{f.n(data[k] ?? 0)}</span>
        </div>
      ))}
    </div>
  );
}

function StatsPanel({ id }: { id: string }) {
  const t = useTranslations("campaigns.stats");
  const tcon = useTranslations("contact.channel");
  const ti = useTranslations("inbox.class");
  const f = useFormat();
  const stats = useQuery({
    queryKey: ["campaign-stats", id],
    queryFn: async () => (await getJson<Stats>(`/v1/campaigns/${id}/stats`)).data,
    refetchInterval: 30_000,
  });
  if (stats.isLoading) return <Skeleton className="rounded-card h-64" />;
  if (!stats.data) return null;
  const s = stats.data;
  const sent = s.totals.sent ?? 0;
  const rate = (k: string) => (sent ? (s.totals[k] ?? 0) / sent : null);
  return (
    <div className="flex flex-col gap-5">
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label={t("key.sent")} value={f.n(sent)} accent="sky" />
        <Stat
          label={t("key.replied")}
          value={f.n(s.totals.replied ?? 0)}
          hint={
            rate("replied") != null ? t("rate", { value: f.pct(rate("replied"), 1) }) : undefined
          }
          accent="violet"
        />
        <Stat
          label={t("key.positive")}
          value={f.n(s.totals.positive ?? 0)}
          hint={
            rate("positive") != null ? t("rate", { value: f.pct(rate("positive"), 1) }) : undefined
          }
          accent="success"
        />
        <Stat
          label={t("key.unsubscribed")}
          value={f.n(s.totals.unsubscribed ?? 0)}
          hint={
            rate("unsubscribed") != null
              ? t("rate", { value: f.pct(rate("unsubscribed"), 1) })
              : undefined
          }
          accent="copper"
        />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle icon={<ListChecks aria-hidden />}>{t("byStep")}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            {s.by_step.length === 0 ? (
              <p className="text-muted text-sm">{t("nothingYet")}</p>
            ) : null}
            {s.by_step.map((row) => (
              <div key={String(row.step)} className="flex flex-col gap-2">
                <p className="text-sm font-bold">{t("step", { n: Number(row.step) })}</p>
                <Bars
                  data={row as Record<string, number>}
                  keys={["sent", "delivered", "bounced"]}
                />
              </div>
            ))}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle icon={<Megaphone aria-hidden />}>{t("byChannel")}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            {Object.keys(s.by_channel).length === 0 ? (
              <p className="text-muted text-sm">{t("nothingYet")}</p>
            ) : null}
            {Object.entries(s.by_channel).map(([channel, row]) => (
              <div key={channel} className="flex flex-col gap-2">
                <p className="text-sm font-bold">{tcon.has(channel) ? tcon(channel) : channel}</p>
                <Bars data={row} keys={["sent", "delivered", "replied", "bounced"]} />
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
      {Object.keys(s.reply_classes).length ? (
        <Card>
          <CardHeader>
            <CardTitle icon={<Mail aria-hidden />}>{t("replies")}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            {Object.entries(s.reply_classes).map(([k, n]) => (
              <Link key={k} href={`/inbox?class=${k}&campaign=${id}`}>
                <Badge
                  tone={k === "interested" ? "success" : k === "unsubscribe" ? "danger" : "neutral"}
                >
                  {ti.has(k) ? ti(k) : k} · <span className="num">{f.n(n)}</span>
                </Badge>
              </Link>
            ))}
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}

function EnrollmentsPanel({ id, editable }: { id: string; editable: boolean }) {
  const t = useTranslations("campaigns");
  const tc = useTranslations("common");
  const f = useFormat();
  const [removing, setRemoving] = useState<Enrollment | null>(null);
  const list = usePaged<Enrollment>(
    ["campaign-enrollments", id],
    async (cursor) =>
      (
        await getJson<Page<Enrollment>>(
          `/v1/campaigns/${id}/enrollments${qs({ cursor, limit: 50 })}`,
        )
      ).data,
  );
  const remove = useAction({
    mutationFn: (talentId: string) =>
      sendJson<void>("DELETE", `/v1/campaigns/${id}/enrollments/${talentId}`),
    invalidate: [
      ["campaign-enrollments", id],
      ["campaign", id],
    ],
    onSuccess: () => setRemoving(null),
  });
  if (list.isLoading) return <Skeleton className="rounded-card h-64" />;
  if (!list.items.length)
    return (
      <EmptyState art="plane" title={t("noEnrollments")} description={t("noEnrollmentsBody")} />
    );
  return (
    <>
      <Card className="overflow-x-auto p-0">
        <Table>
          <THead>
            <tr>
              <Th>{t("person")}</Th>
              <Th>{t("state")}</Th>
              <Th>{t("lastStep")}</Th>
              <Th>{t("enrolledAt")}</Th>
              {editable ? <Th className="w-12">{tc("actions")}</Th> : null}
            </tr>
          </THead>
          <tbody>
            {list.items.map((e) => (
              <Tr key={e.id}>
                <Td>
                  <Link
                    href={`/talent/${e.talent_id}`}
                    className="hover:text-accent font-medium hover:underline"
                  >
                    {e.display_name ?? e.talent_id}
                  </Link>
                  {e.personal_line ? (
                    <p className="text-muted line-clamp-1 max-w-md text-xs">{e.personal_line}</p>
                  ) : null}
                </Td>
                <Td>
                  <StatusBadge status={e.state} namespace="campaigns.enrollment" />
                  {e.stopped_reason ? (
                    <p className="text-muted mt-0.5 text-xs">
                      {t.has(`stopReason.${e.stopped_reason}`)
                        ? t(`stopReason.${e.stopped_reason}`)
                        : e.stopped_reason}
                    </p>
                  ) : null}
                </Td>
                <Td className="num">{f.n(e.last_step)}</Td>
                <Td className="text-muted text-xs whitespace-nowrap">
                  {f.date(e.enrolled_at, true)}
                </Td>
                {editable ? (
                  <Td>
                    {["queued", "active"].includes(e.state) ? (
                      <Button
                        size="icon-sm"
                        variant="ghost"
                        onClick={() => setRemoving(e)}
                        aria-label={t("removeEnrollment", { name: e.display_name ?? "" })}
                      >
                        <UserMinus aria-hidden />
                      </Button>
                    ) : null}
                  </Td>
                ) : null}
              </Tr>
            ))}
          </tbody>
        </Table>
      </Card>
      <LoadMore
        hasNext={Boolean(list.hasNextPage)}
        loading={list.isFetchingNextPage}
        onClick={() => list.fetchNextPage()}
      />
      <Confirm
        open={Boolean(removing)}
        onOpenChange={(open) => !open && setRemoving(null)}
        title={t("removeEnrollment", { name: removing?.display_name ?? "" })}
        description={t("removeEnrollmentBody")}
        confirmLabel={tc("remove")}
        pending={remove.isPending}
        onConfirm={() => removing && remove.mutate(removing.talent_id)}
      />
    </>
  );
}

export function CampaignDetail({ id }: { id: string }) {
  const t = useTranslations("campaigns");
  const tc = useTranslations("common");
  const locale = useLocale();
  const f = useFormat();
  const router = useRouter();
  const memberName = useMemberName();
  const { atLeast } = useSession();
  const [launching, setLaunching] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const campaign = useQuery({
    queryKey: ["campaign", id],
    queryFn: async () => (await getJson<Campaign>(`/v1/campaigns/${id}`)).data,
    retry: false,
    refetchInterval: 20_000,
  });
  const c = campaign.data;
  const editable = Boolean(c && c.status === "draft" && atLeast("recruiter"));
  const preview = useQuery({
    queryKey: ["campaign-preview", id],
    enabled: editable,
    queryFn: () => sendJson<Schemas["PreviewOut"]>("POST", `/v1/campaigns/${id}/preview`),
    staleTime: 60_000,
    retry: false,
  });
  const lifecycle = useAction({
    mutationFn: (action: "pause" | "resume" | "cancel") =>
      sendJson<Campaign>("POST", `/v1/campaigns/${id}/${action}`),
    invalidate: [["campaign", id], ["campaigns"]],
    onSuccess: () => setCancelling(false),
  });
  const clone = useAction({
    mutationFn: () => sendJson<Campaign>("POST", `/v1/campaigns/${id}/clone`),
    invalidate: [["campaigns"]],
    onSuccess: (copy) => router.push(`/campaigns/${copy.id}`),
  });
  if (campaign.isLoading) return <Skeleton className="rounded-card h-96" />;
  if (campaign.error instanceof ApiError && campaign.error.status === 404) {
    return (
      <EmptyState
        art="plane"
        title={t("notFound")}
        action={
          <Link href="/campaigns" className={buttonVariants({ variant: "outline" })}>
            {t("back")}
          </Link>
        }
      />
    );
  }
  if (!c)
    return (
      <ErrorState
        title={t("loadError")}
        action={
          <Button onClick={() => campaign.refetch()}>
            <RotateCcw aria-hidden />
            {tc("retry")}
          </Button>
        }
      />
    );
  const canAct = atLeast("recruiter");
  const lintPassed = Boolean(preview.data?.lint.passed);
  const launchable = editable && lintPassed && (preview.data?.audience.included ?? 0) > 0;
  return (
    <div className="flex flex-col gap-5">
      <Link
        href="/campaigns"
        className="text-muted hover:text-fg inline-flex w-fit items-center gap-1 text-sm"
      >
        <ArrowRight className="size-4 ltr:rotate-180" aria-hidden />
        {t("back")}
      </Link>
      <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div className="flex min-w-0 flex-col gap-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={c.status} namespace="campaigns.status" />
            <Badge tone="violet">{t(`goal.${c.goal}`)}</Badge>
            <Badge>{tc(c.locale === "fa" ? "languages.fa" : "languages.en")}</Badge>
            {c.pause_reason ? (
              <Badge tone="copper">
                {t.has(`pauseReason.${c.pause_reason}`)
                  ? t(`pauseReason.${c.pause_reason}`)
                  : c.pause_reason}
              </Badge>
            ) : null}
          </div>
          <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">{c.name}</h1>
          <p className="text-muted text-sm">
            {c.role_title ? `${c.role_title} · ` : ""}
            {t("ownedBy", { name: memberName(c.owner_id) ?? tc("unknown") })} ·{" "}
            {c.launched_at
              ? t("launchedAt", { date: f.date(c.launched_at) })
              : t("createdAt", { date: f.date(c.created_at) })}
          </p>
        </div>
        {canAct ? (
          <div className="flex flex-wrap items-center gap-2">
            {c.status === "draft" ? (
              <Button variant="primary" disabled={!launchable} onClick={() => setLaunching(true)}>
                <Rocket aria-hidden />
                {t("launchCta")}
              </Button>
            ) : null}
            {c.status === "pending_approval" ? (
              <Link href="/approvals" className={buttonVariants({ variant: "soft" })}>
                <Hourglass aria-hidden />
                {t("awaitingApproval")}
              </Link>
            ) : null}
            {c.status === "running" ? (
              <Button
                variant="outline"
                onClick={() => lifecycle.mutate("pause")}
                disabled={lifecycle.isPending}
              >
                <Pause aria-hidden />
                {t("pause")}
              </Button>
            ) : null}
            {c.status === "paused" ? (
              <Button
                variant="primary"
                onClick={() => lifecycle.mutate("resume")}
                disabled={lifecycle.isPending}
              >
                <Play aria-hidden />
                {t("resume")}
              </Button>
            ) : null}
            <Menu>
              <MenuTrigger asChild>
                <Button variant="ghost" size="icon" aria-label={tc("actions")}>
                  <MoreHorizontal aria-hidden />
                </Button>
              </MenuTrigger>
              <MenuContent>
                <MenuItem onSelect={() => clone.mutate(undefined)}>
                  <Copy aria-hidden />
                  {t("clone")}
                </MenuItem>
                {["draft", "pending_approval", "running", "paused"].includes(c.status) ? (
                  <MenuItem onSelect={() => setCancelling(true)} className="text-danger">
                    <Ban aria-hidden />
                    {t("cancel")}
                  </MenuItem>
                ) : null}
              </MenuContent>
            </Menu>
          </div>
        ) : null}
      </div>
      {editable && preview.data && !launchable ? (
        <p className="rounded-control border-copper/30 bg-copper/10 text-copper-700 dark:text-copper border px-3 py-2 text-sm">
          {!lintPassed ? t("fixLint") : t("emptyAudience")}
        </p>
      ) : null}
      <Tabs
        defaultValue={c.status === "draft" ? "steps" : "stats"}
        dir={locale === "fa" ? "rtl" : "ltr"}
      >
        <TabsList className="mb-4">
          <TabsTrigger value="steps">
            <ListChecks aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em]" />
            {t("tabs.steps")}
          </TabsTrigger>
          {c.status === "draft" ? (
            <TabsTrigger value="preview">
              <Eye aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em]" />
              {t("tabs.preview")}
            </TabsTrigger>
          ) : null}
          <TabsTrigger value="enrollments">
            <Users aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em]" />
            {t("tabs.enrollments")}
          </TabsTrigger>
          <TabsTrigger value="stats">
            <ChartColumn
              aria-hidden
              className="me-2 inline-block size-4 shrink-0 align-[-0.15em]"
            />
            {t("tabs.stats")}
          </TabsTrigger>
        </TabsList>
        <TabsContent value="steps">
          <StepsEditor key={c.version} campaign={c} editable={editable} />
        </TabsContent>
        {c.status === "draft" ? (
          <TabsContent value="preview">
            <PreviewPanel
              campaignId={id}
              editable={editable}
              preview={preview.data}
              loading={preview.isFetching}
              onRefresh={() => preview.refetch()}
            />
          </TabsContent>
        ) : null}
        <TabsContent value="enrollments">
          <EnrollmentsPanel id={id} editable={canAct && ["running", "paused"].includes(c.status)} />
        </TabsContent>
        <TabsContent value="stats">
          <StatsPanel id={id} />
        </TabsContent>
      </Tabs>
      {launching ? (
        <LaunchDialog campaignId={id} preview={preview.data} open onOpenChange={setLaunching} />
      ) : null}
      <Confirm
        open={cancelling}
        onOpenChange={setCancelling}
        title={t("cancel")}
        description={t("cancelConfirm")}
        confirmLabel={t("cancel")}
        danger
        pending={lifecycle.isPending}
        onConfirm={() => lifecycle.mutate("cancel")}
      />
    </div>
  );
}
