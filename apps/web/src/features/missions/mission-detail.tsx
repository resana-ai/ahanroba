"use client";

import { Badge } from "@resana/ui/badge";
import { Button, buttonVariants } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { cn } from "@resana/ui/cn";
import { EmptyState, ErrorState, Progress, Skeleton, Stat } from "@resana/ui/feedback";
import { Textarea } from "@resana/ui/input";
import { SectionTitle } from "@resana/ui/section-title";
import { Segmented, SegmentedItem } from "@resana/ui/segmented";
import { Checkbox } from "@resana/ui/toggles";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowRight,
  Ban,
  Bot,
  Check,
  CircleCheck,
  CircleSlash,
  CircleX,
  Globe2,
  Hourglass,
  LayoutGrid,
  Megaphone,
  Pencil,
  Quote,
  RotateCcw,
  Sparkles,
  UsersRound,
  X,
} from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { ChipInput } from "@/components/data/chips";
import { Confirm } from "@/components/data/confirm";
import { LoadMore } from "@/components/data/load-more";
import { StatusBadge } from "@/components/data/status-badge";
import { useSession } from "@/components/shell/session-context";
import { ContactStrip } from "@/components/talent/badges";
import { Link, useRouter } from "@/i18n/navigation";
import { ApiError, getJson, qs, type Schemas, sendJson } from "@/lib/api/client";
import { useEventStream } from "@/lib/event-stream";
import { useFormat } from "@/lib/format";
import { type Page, usePaged } from "@/lib/paged";
import { useAction } from "@/lib/use-api";
import { MatchReview } from "./match-review";
import { MissionRecovery, type RecoveryMode, recoveryInterval } from "./mission-recovery";

type Mission = Schemas["MissionOut"] & { retry_mode?: RecoveryMode | null };
type Item = Schemas["ShortlistItemOut"];
type Requirement = { text: string; kind: string };
type Preview = {
  requirements?: Requirement[];
  queries?: string[];
  rejected_requirements?: { text: string; reason: string }[];
};

const LIVE = new Set(["draft", "running"]);
const REVIEW = new Set(["shortlist_ready", "budget_exhausted", "completed"]);

function BriefReview({ mission }: { mission: Mission }) {
  const t = useTranslations("missions.briefReview");
  const preview = (mission.brief_preview ?? {}) as Preview;
  const [requirements, setRequirements] = useState<Requirement[]>(preview.requirements ?? []);
  const [queries, setQueries] = useState<string[]>(preview.queries ?? []);
  const confirm = useAction({
    mutationFn: () =>
      sendJson<Mission>("POST", `/v1/missions/${mission.id}/brief/confirm`, {
        requirements,
        queries,
      }),
    invalidate: [["mission", mission.id], ["missions"]],
    success: t("confirmed"),
  });
  return (
    <Card className="border-violet/30">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Sparkles className="text-violet size-4" aria-hidden />
          {t("title")}
        </CardTitle>
        <p className="text-muted text-sm">{t("hint")}</p>
      </CardHeader>
      <CardContent className="flex flex-col gap-5">
        <section className="flex flex-col gap-2">
          <SectionTitle as="h3" className="text-sm font-bold">
            {t("requirements")}
          </SectionTitle>
          <ul className="flex flex-col gap-1.5">
            {requirements.map((r, i) => (
              <li
                key={`${r.text}-${i}`}
                className="rounded-control border-line flex items-center justify-between gap-2 border px-3 py-2 text-sm"
              >
                <span className="flex items-center gap-2">
                  <Badge tone={r.kind === "must" ? "violet" : "sky"}>
                    {t(r.kind === "must" ? "must" : "nice")}
                  </Badge>
                  {r.text}
                </span>
                <Button
                  size="icon-sm"
                  variant="ghost"
                  onClick={() => setRequirements(requirements.filter((_, j) => j !== i))}
                  aria-label={t("removeRequirement", { text: r.text })}
                >
                  <X aria-hidden />
                </Button>
              </li>
            ))}
          </ul>
        </section>
        <section className="flex flex-col gap-2">
          <label htmlFor="queries" className="text-sm font-bold">
            {t("queries")}
          </label>
          <ChipInput id="queries" value={queries} onChange={(v) => setQueries(v.slice(0, 8))} />
          <p className="text-muted text-xs">{t("queriesHint")}</p>
        </section>
        {preview.rejected_requirements?.length ? (
          <section className="rounded-control border-copper/30 bg-copper/10 flex flex-col gap-2 border p-3">
            <h3 className="text-copper-700 dark:text-copper flex items-center gap-2 text-sm font-bold">
              <CircleSlash className="size-4" aria-hidden />
              {t("rejected")}
            </h3>
            <ul className="flex flex-col gap-1 text-sm">
              {preview.rejected_requirements.map((r) => (
                <li key={r.text}>
                  <span className="font-medium">{r.text}</span> —{" "}
                  <span className="text-muted">{r.reason}</span>
                </li>
              ))}
            </ul>
          </section>
        ) : null}
        <div className="flex justify-end">
          <Button
            variant="primary"
            onClick={() => confirm.mutate(undefined)}
            disabled={!requirements.length || !queries.length || confirm.isPending}
          >
            <Check aria-hidden />
            {t("confirm")}
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

function LiveProgress({ mission }: { mission: Mission }) {
  const t = useTranslations("missions.progress");
  const f = useFormat();
  const p = mission.progress as {
    found?: number;
    assessed?: number;
    excluded?: number;
    shortlisted?: number;
    excluded_by_reason?: Record<string, number>;
    stage?: string;
  };
  const budget = Number((mission.budget as { max_assessed?: number }).max_assessed ?? 0);
  return (
    <Card className="flex flex-col gap-4 p-5" aria-live="polite">
      <div className="flex items-center gap-3">
        <span className="bg-flow rtl:bg-flow-rtl relative flex size-10 items-center justify-center rounded-full text-white">
          <Bot className="size-5" aria-hidden />
          {mission.status === "running" ? (
            <span aria-hidden className="bg-violet/30 absolute inset-0 animate-ping rounded-full" />
          ) : null}
        </span>
        <div>
          <p className="font-bold">{t(`stage.${p.stage ?? mission.status}`)}</p>
          <p className="text-muted text-xs">{t("liveHint")}</p>
        </div>
      </div>
      <div className="grid gap-3 sm:grid-cols-4">
        <Stat label={t("found")} value={f.n(p.found ?? 0)} accent="sky" />
        <Stat
          label={t("assessed")}
          value={f.n(p.assessed ?? 0)}
          hint={budget ? t("ofBudget", { budget: f.n(budget) }) : undefined}
          accent="violet"
        />
        <Stat label={t("excluded")} value={f.n(p.excluded ?? 0)} accent="copper" />
        <Stat
          label={t("shortlisted")}
          value={f.n(p.shortlisted ?? 0)}
          hint={t("ofTarget", { target: f.n(mission.target_count) })}
          accent="success"
        />
      </div>
      <Progress
        value={Math.min(
          100,
          Math.round(((p.shortlisted ?? 0) / Math.max(mission.target_count, 1)) * 100),
        )}
        label={t("shortlisted")}
      />
      {p.excluded_by_reason && Object.keys(p.excluded_by_reason).length ? (
        <div className="flex flex-wrap gap-1.5">
          {Object.entries(p.excluded_by_reason).map(([reason, n]) => (
            <Badge key={reason}>
              {t.has(`reason.${reason}`) ? t(`reason.${reason}`) : reason}:{" "}
              <span className="num">{f.n(n)}</span>
            </Badge>
          ))}
        </div>
      ) : null}
    </Card>
  );
}

function ShortlistCard({
  item,
  missionId,
  selected,
  onToggle,
  canWrite,
}: {
  item: Item;
  missionId: string;
  selected: boolean;
  onToggle: () => void;
  canWrite: boolean;
}) {
  const t = useTranslations("missions.shortlist");
  const f = useFormat();
  const [editing, setEditing] = useState(false);
  const [message, setMessage] = useState(item.edited_message ?? item.draft_message ?? "");
  const decide = useAction({
    mutationFn: (body: {
      decision: "approved" | "edited" | "discarded";
      edited_message?: string;
    }) => sendJson<Item>("POST", `/v1/missions/${missionId}/shortlist/${item.id}/decision`, body),
    invalidate: [
      ["shortlist", missionId],
      ["mission", missionId],
    ],
    onSuccess: () => setEditing(false),
  });
  const own = item.source === "own";
  const ref = item.talent_ref ?? "";
  const href = own
    ? `/talent/${encodeURIComponent(ref)}`
    : `/network/${encodeURIComponent(ref.replace(/^network:/, ""))}`;
  if (!ref) return <Card className="text-muted p-4 text-sm">{t("noLongerReviewable")}</Card>;
  const decided = item.decision !== "pending";
  return (
    <Card
      className={cn(
        "flex flex-col gap-4 p-5 transition",
        item.decision === "discarded" && "opacity-60",
        (item.decision === "approved" || item.decision === "edited") && "border-success/40",
      )}
    >
      <div className="flex items-start gap-3">
        {canWrite ? (
          <Checkbox
            className="mt-1"
            checked={selected}
            onCheckedChange={onToggle}
            aria-label={t("select", { name: item.display_name ?? item.headline ?? "" })}
          />
        ) : null}
        <span className="num bg-surface-2 flex size-8 shrink-0 items-center justify-center rounded-full text-sm font-bold">
          {f.n(item.rank)}
        </span>
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <div className="flex flex-wrap items-center gap-2">
            <Link href={href} className="hover:text-accent font-bold hover:underline">
              {item.display_name ?? item.headline ?? t("networkMember")}
            </Link>
            <Badge tone={own ? "sky" : "violet"}>
              {own ? <UsersRound aria-hidden /> : <Globe2 aria-hidden />}
              {own ? t("own") : t("network")}
            </Badge>
            {decided ? (
              <StatusBadge
                status={item.decision === "edited" ? "approved" : item.decision}
                namespace="missions.decision"
              />
            ) : null}
          </div>
          {item.headline && item.display_name ? (
            <p className="text-muted text-sm">{item.headline}</p>
          ) : null}
          <div className="text-muted flex flex-wrap items-center gap-2 text-xs">
            <ContactStrip states={item.contactability} compact />
            {item.freshness ? <span>{item.freshness}</span> : null}
            <span className="num">{t("score", { value: f.pct(item.score) })}</span>
          </div>
        </div>
      </div>
      <ul className="flex flex-col gap-1.5">
        {item.reasons.map((r, i) => (
          <li key={i} className="flex items-start gap-2 text-sm">
            <Check className="text-success mt-0.5 size-4 shrink-0" aria-hidden />
            <span>
              {String(r.text ?? "")}
              {r.evidence_field ? (
                <span className="bg-surface-2 text-muted ms-1.5 rounded px-1.5 text-[0.7rem]">
                  {t.has(`field.${String(r.evidence_field)}`)
                    ? t(`field.${String(r.evidence_field)}`)
                    : String(r.evidence_field)}
                </span>
              ) : null}
            </span>
          </li>
        ))}
        {item.gaps.map((g) => (
          <li key={g} className="text-muted flex items-start gap-2 text-sm">
            <CircleSlash className="text-copper mt-0.5 size-4 shrink-0" aria-hidden />
            {t("gap", { text: g })}
          </li>
        ))}
      </ul>
      {item.evidence.length ? (
        <details className="text-sm">
          <summary className="text-accent cursor-pointer text-xs">
            {t("evidence", { count: item.evidence.length })}
          </summary>
          <ul className="mt-2 flex flex-col gap-1.5">
            {item.evidence.map((e, i) => (
              <li
                key={i}
                className="rounded-control bg-surface-2/60 flex items-start gap-2 px-3 py-2 text-xs"
              >
                <Quote className="text-muted mt-0.5 size-3 shrink-0" aria-hidden />
                <span>
                  <span className="font-medium">{String(e.requirement ?? "")}</span>
                  <span className="text-muted">
                    {" "}
                    —{" "}
                    {t.has(`field.${String(e.field)}`)
                      ? t(`field.${String(e.field)}`)
                      : String(e.field ?? "")}
                    :{" "}
                  </span>
                  <Link href={href} className="text-accent hover:underline">
                    <bdi>{String(e.value ?? "")}</bdi>
                  </Link>
                </span>
              </li>
            ))}
          </ul>
        </details>
      ) : null}
      <MatchReview missionId={missionId} itemId={item.id} href={href} network={!own} />
      {item.draft_message || item.edited_message ? (
        <div className="flex flex-col gap-2">
          <p className="text-muted text-xs font-medium">
            {item.edited_message ? t("editedMessage") : t("draftMessage")}
          </p>
          {editing ? (
            <>
              <label htmlFor={`msg-${item.id}`} className="sr-only">
                {t("draftMessage")}
              </label>
              <Textarea
                id={`msg-${item.id}`}
                rows={5}
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                maxLength={2000}
              />
            </>
          ) : (
            <p
              className="rounded-control border-line bg-surface-2/50 border px-3 py-2 text-sm leading-7 whitespace-pre-line"
              dir="auto"
            >
              {item.edited_message ?? item.draft_message}
            </p>
          )}
        </div>
      ) : null}
      {canWrite ? (
        <div className="flex flex-wrap items-center gap-2">
          {editing ? (
            <>
              <Button
                size="sm"
                variant="primary"
                onClick={() =>
                  decide.mutate({ decision: "edited", edited_message: message.trim() })
                }
                disabled={!message.trim() || decide.isPending}
              >
                <Check aria-hidden />
                {t("saveAndApprove")}
              </Button>
              <Button size="sm" variant="ghost" onClick={() => setEditing(false)}>
                <X aria-hidden />
                {t("cancelEdit")}
              </Button>
            </>
          ) : (
            <>
              <Button
                size="sm"
                variant={item.decision === "approved" ? "soft" : "primary"}
                onClick={() => decide.mutate({ decision: "approved" })}
                disabled={decide.isPending}
              >
                <Check aria-hidden />
                {t("approve")}
              </Button>
              {item.draft_message ? (
                <Button size="sm" variant="outline" onClick={() => setEditing(true)}>
                  <Pencil aria-hidden />
                  {t("edit")}
                </Button>
              ) : null}
              <Button
                size="sm"
                variant="ghost"
                className="text-danger"
                onClick={() => decide.mutate({ decision: "discarded" })}
                disabled={decide.isPending}
              >
                <X aria-hidden />
                {t("discard")}
              </Button>
            </>
          )}
        </div>
      ) : null}
    </Card>
  );
}

function Shortlist({ mission, canWrite }: { mission: Mission; canWrite: boolean }) {
  const t = useTranslations("missions.shortlist");
  const router = useRouter();
  const [decision, setDecision] = useState<"" | "pending" | "approved" | "discarded">("");
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const list = usePaged<Item>(
    ["shortlist", mission.id, decision],
    async (cursor) =>
      (
        await getJson<Page<Item>>(
          `/v1/missions/${mission.id}/shortlist${qs({ decision, cursor, limit: 50 })}`,
        )
      ).data,
  );
  const bulk = useAction({
    mutationFn: (value: "approved" | "discarded") =>
      sendJson("POST", `/v1/missions/${mission.id}/shortlist/bulk-decision`, {
        item_ids: [...selected],
        decision: value,
      }),
    invalidate: [
      ["shortlist", mission.id],
      ["mission", mission.id],
    ],
    onSuccess: () => setSelected(new Set()),
  });
  const campaign = useAction({
    mutationFn: () =>
      sendJson<Schemas["CampaignOut"]>("POST", `/v1/missions/${mission.id}/campaign`),
    invalidate: [["campaigns"]],
    onSuccess: (c) => router.push(`/campaigns/${c.id}`),
  });
  const counts = mission.shortlist_counts;
  const approved = (counts.approved ?? 0) + (counts.edited ?? 0);
  return (
    <section className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Segmented
          aria-label={t("all")}
          value={decision || "all"}
          onValueChange={(v) => setDecision(v === "all" ? "" : (v as typeof decision))}
        >
          <SegmentedItem value="all">
            <LayoutGrid aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em]" />
            {t("all")}
          </SegmentedItem>
          <SegmentedItem value="pending">
            <Hourglass aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em]" />
            {t("pending", { count: counts.pending ?? 0 })}
          </SegmentedItem>
          <SegmentedItem value="approved">
            <CircleCheck
              aria-hidden
              className="me-2 inline-block size-4 shrink-0 align-[-0.15em]"
            />
            {t("approved", { count: approved })}
          </SegmentedItem>
          <SegmentedItem value="discarded">
            <CircleX aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em]" />
            {t("discarded", { count: counts.discarded ?? 0 })}
          </SegmentedItem>
        </Segmented>
        {canWrite ? (
          <div className="flex flex-wrap gap-2">
            {selected.size ? (
              <>
                <Button
                  size="sm"
                  variant="soft"
                  onClick={() => bulk.mutate("approved")}
                  disabled={bulk.isPending}
                >
                  <Check aria-hidden />
                  {t("approveSelected", { count: selected.size })}
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => bulk.mutate("discarded")}
                  disabled={bulk.isPending}
                >
                  <X aria-hidden />
                  {t("discardSelected", { count: selected.size })}
                </Button>
              </>
            ) : null}
            <Button
              size="sm"
              variant="primary"
              onClick={() => campaign.mutate(undefined)}
              disabled={!approved || campaign.isPending}
            >
              <Megaphone aria-hidden />
              {t("toCampaign", { count: approved })}
            </Button>
          </div>
        ) : null}
      </div>
      {list.isLoading ? <Skeleton className="rounded-card h-64" /> : null}
      {!list.isLoading && list.items.length === 0 ? (
        <EmptyState art="spark" title={t("empty")} />
      ) : null}
      <div className="grid gap-4 xl:grid-cols-2">
        {list.items.map((item) => (
          <ShortlistCard
            key={item.id}
            item={item}
            missionId={mission.id}
            canWrite={canWrite}
            selected={selected.has(item.id)}
            onToggle={() =>
              setSelected((prev) => {
                const next = new Set(prev);
                if (next.has(item.id)) next.delete(item.id);
                else next.add(item.id);
                return next;
              })
            }
          />
        ))}
      </div>
      <LoadMore
        hasNext={Boolean(list.hasNextPage)}
        loading={list.isFetchingNextPage}
        onClick={() => list.fetchNextPage()}
      />
    </section>
  );
}

export function MissionDetail({ id }: { id: string }) {
  const t = useTranslations("missions");
  const tc = useTranslations("common");
  const f = useFormat();
  const client = useQueryClient();
  const { atLeast } = useSession();
  const [cancelling, setCancelling] = useState(false);
  const query = useQuery({
    queryKey: ["mission", id],
    queryFn: async () => (await getJson<Mission>(`/v1/missions/${id}`)).data,
    refetchInterval: ({ state }) => recoveryInterval(state.data),
    retry: false,
  });
  const mission = query.data;
  useEventStream(
    mission && LIVE.has(mission.status) ? `/api/v1/missions/${id}/events` : null,
    (event) => {
      client.setQueryData<Mission>(["mission", id], (prev) =>
        prev ? { ...prev, status: event.status, progress: event.progress ?? prev.progress } : prev,
      );
      if (event.status !== mission?.status) client.invalidateQueries({ queryKey: ["mission", id] });
    },
    () => {
      client.invalidateQueries({ queryKey: ["mission", id] });
      client.invalidateQueries({ queryKey: ["shortlist", id] });
    },
  );
  const cancel = useAction({
    mutationFn: () => sendJson<Mission>("POST", `/v1/missions/${id}/cancel`),
    invalidate: [["mission", id], ["missions"]],
    onSuccess: () => setCancelling(false),
  });
  if (query.isLoading) return <Skeleton className="rounded-card h-96" />;
  if (query.error instanceof ApiError && query.error.status === 404) {
    return (
      <EmptyState
        art="spark"
        title={t("notFound")}
        action={
          <Link href="/missions" className={buttonVariants({ variant: "outline" })}>
            {t("back")}
          </Link>
        }
      />
    );
  }
  if (!mission)
    return (
      <ErrorState
        title={t("loadError")}
        action={
          <Button onClick={() => query.refetch()}>
            <RotateCcw aria-hidden />
            {tc("retry")}
          </Button>
        }
      />
    );
  const canWrite = atLeast("recruiter");
  const active = ["draft", "brief_pending", "running", "paused"].includes(mission.status);
  return (
    <div className="flex flex-col gap-5">
      <Link
        href="/missions"
        className="text-muted hover:text-fg inline-flex w-fit items-center gap-1 text-sm"
      >
        <ArrowRight className="size-4 ltr:rotate-180" aria-hidden />
        {t("back")}
      </Link>
      <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div className="flex min-w-0 flex-col gap-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={mission.status} namespace="missions.status" />
            {mission.sources.map((s) => (
              <Badge key={s} tone={s === "network" ? "violet" : "sky"}>
                {t(`sources.${s}`)}
              </Badge>
            ))}
            <Badge>{t("target", { count: mission.target_count })}</Badge>
          </div>
          <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">{mission.title}</h1>
          <p className="text-muted max-w-3xl text-sm">{mission.brief}</p>
          <p className="text-muted text-xs">{f.date(mission.created_at, true)}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {mission.pool_id ? (
            <Link
              href={`/pools/${mission.pool_id}`}
              className={buttonVariants({ variant: "outline" })}
            >
              <UsersRound aria-hidden />
              {t("openPool")}
            </Link>
          ) : null}
          {canWrite && active ? (
            <Button variant="ghost" className="text-danger" onClick={() => setCancelling(true)}>
              <Ban aria-hidden />
              {t("cancel")}
            </Button>
          ) : null}
        </div>
      </div>
      {mission.must_have.length || mission.nice_to_have.length ? (
        <div className="flex flex-wrap gap-1.5">
          {mission.must_have.map((m) => (
            <Badge key={m} tone="violet">
              {m}
            </Badge>
          ))}
          {mission.nice_to_have.map((m) => (
            <Badge key={m} tone="sky">
              {m}
            </Badge>
          ))}
        </div>
      ) : null}
      {mission.status === "paused" ? (
        <MissionRecovery
          mode={mission.retry_mode}
          reason={mission.status_reason}
          checking={query.isFetching}
          failed={query.isRefetchError}
          onCheck={() => void query.refetch()}
        />
      ) : mission.status_reason ? (
        <p className="rounded-control border-copper/30 bg-copper/10 text-copper-700 dark:text-copper border px-3 py-2 text-sm">
          {t.has(`statusReason.${mission.status_reason}`)
            ? t(`statusReason.${mission.status_reason}`)
            : mission.status_reason}
        </p>
      ) : null}
      {mission.status === "brief_pending" && canWrite ? <BriefReview mission={mission} /> : null}
      {LIVE.has(mission.status) || mission.status === "brief_pending" ? (
        <LiveProgress mission={mission} />
      ) : null}
      {REVIEW.has(mission.status) || mission.status === "cancelled" ? (
        <>
          <LiveProgress mission={mission} />
          <Shortlist mission={mission} canWrite={canWrite && mission.status !== "cancelled"} />
        </>
      ) : null}
      <Confirm
        open={cancelling}
        onOpenChange={setCancelling}
        title={t("cancel")}
        description={t("cancelBody")}
        confirmLabel={t("cancel")}
        danger
        pending={cancel.isPending}
        onConfirm={() => cancel.mutate(undefined)}
      />
    </div>
  );
}
