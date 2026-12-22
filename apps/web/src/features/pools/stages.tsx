"use client";

import { Badge } from "@resana/ui/badge";
import { Card } from "@resana/ui/card";
import { cn } from "@resana/ui/cn";
import { Skeleton } from "@resana/ui/feedback";
import { Segmented, SegmentedItem } from "@resana/ui/segmented";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@resana/ui/select";
import { LayoutGrid } from "lucide-react";
import { useTranslations } from "next-intl";

import { LoadMore } from "@/components/data/load-more";
import { getJson, qs } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useMemberName } from "@/lib/members";
import { type Page, usePaged } from "@/lib/paged";

import { type Member, MemberCell } from "./member-cell";

export const STAGES = [
  "new",
  "contacted",
  "replied",
  "interested",
  "not_now",
  "not_a_fit",
  "handed_off",
] as const;
export type Stage = (typeof STAGES)[number];
export type StageCounts = Partial<Record<Stage, number>>;

const TONES = {
  new: "neutral",
  contacted: "sky",
  replied: "violet",
  interested: "success",
  not_now: "copper",
  not_a_fit: "danger",
  handed_off: "flow",
} as const satisfies Record<Stage, string>;

const BAR = {
  new: "bg-ink-400/45",
  contacted: "bg-sky",
  replied: "bg-violet",
  interested: "bg-success",
  not_now: "bg-copper",
  not_a_fit: "bg-red-copper",
  handed_off: "bg-flow rtl:bg-flow-rtl",
} as const satisfies Record<Stage, string>;

/** Where a pool's people stand, as one bar split by stage and a short legend under it. */
export function StageSummary({
  counts,
  total,
  className,
}: {
  counts: StageCounts;
  total: number;
  className?: string;
}) {
  const t = useTranslations("pools.stages");
  const f = useFormat();
  const present = STAGES.filter((s) => (counts[s] ?? 0) > 0);
  if (!total || !present.length) return null;
  const label = present.map((s) => `${t(s)}: ${f.n(counts[s])}`).join(", ");
  return (
    <div className={cn("flex flex-col gap-2", className)}>
      <div
        role="img"
        aria-label={label}
        className="bg-surface-2 flex h-2 gap-0.5 overflow-hidden rounded-full"
      >
        {present.map((s) => (
          <span
            key={s}
            className={cn("h-full first:rounded-s-full last:rounded-e-full", BAR[s])}
            style={{ width: `${((counts[s] ?? 0) / total) * 100}%` }}
          />
        ))}
      </div>
      <ul aria-hidden className="text-muted flex flex-wrap gap-x-3 gap-y-1 text-xs">
        {present.map((s) => (
          <li key={s} className="flex items-center gap-1.5">
            <span className={cn("size-2 rounded-full", BAR[s])} />
            {t(s)}
            <span className="text-fg num font-medium">{f.n(counts[s])}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function StageBadge({ stage }: { stage: Stage }) {
  const t = useTranslations("pools.stages");
  return <Badge tone={TONES[stage]}>{t(stage)}</Badge>;
}

export function StageSelect({
  value,
  onChange,
  disabled,
  label,
}: {
  value: Stage;
  onChange: (stage: Stage) => void;
  disabled?: boolean;
  label: string;
}) {
  const t = useTranslations("pools.stages");
  return (
    <Select value={value} onValueChange={(next) => onChange(next as Stage)} disabled={disabled}>
      <SelectTrigger aria-label={label} className="h-8 w-40 text-xs">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {STAGES.map((s) => (
          <SelectItem key={s} value={s}>
            {t(s)}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

export function StageHint({ member }: { member: Member }) {
  const t = useTranslations("pools.stageReason");
  const tc = useTranslations("common");
  const f = useFormat();
  const memberName = useMemberName();
  if (!member.stage_changed_at || !member.stage_reason) return null;
  const key = member.stage_reason.startsWith("reply:") ? "reply" : member.stage_reason;
  const label =
    key === "manual"
      ? t("manual", { name: memberName(member.stage_changed_by) ?? tc("unknown") })
      : t.has(key)
        ? t(key)
        : member.stage_reason;
  return (
    <p className="text-muted text-xs">
      {label} · {f.ago(member.stage_changed_at)}
    </p>
  );
}

export function StageFilter({
  counts,
  total,
  value,
  onChange,
}: {
  counts: StageCounts;
  total: number;
  value: Stage | "all";
  onChange: (value: Stage | "all") => void;
}) {
  const t = useTranslations("pools");
  const f = useFormat();
  return (
    <div className="-mx-4 overflow-x-auto px-4 pb-1 sm:mx-0 sm:px-0">
      <Segmented
        value={value}
        onValueChange={(next) => onChange(next as Stage | "all")}
        aria-label={t("stageFilter")}
        className="w-max"
      >
        <SegmentedItem value="all">
          <LayoutGrid aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em]" />
          {t("allStages")}
          <span className="text-muted tabular-nums">{f.n(total)}</span>
        </SegmentedItem>
        {STAGES.map((s) => (
          <SegmentedItem key={s} value={s}>
            {t(`stages.${s}`)}
            <span className="text-muted tabular-nums">{f.n(counts[s] ?? 0)}</span>
          </SegmentedItem>
        ))}
      </Segmented>
    </div>
  );
}

function StageColumn({
  poolId,
  stage,
  count,
  canWrite,
  pending,
  onMove,
}: {
  poolId: string;
  stage: Stage;
  count: number;
  canWrite: boolean;
  pending: boolean;
  onMove: (refs: string[], stage: Stage) => void;
}) {
  const t = useTranslations("pools");
  const f = useFormat();
  const members = usePaged<Member>(
    ["pool", poolId, "members", "board", stage],
    async (cursor) =>
      (
        await getJson<Page<Member>>(
          `/v1/pools/${poolId}/members${qs({ limit: 20, cursor, stage })}`,
        )
      ).data,
  );
  const heading = `stage-${stage}`;
  return (
    <section
      aria-labelledby={heading}
      className="rounded-card bg-surface-2 flex w-72 shrink-0 flex-col gap-2 p-3"
    >
      <h2 id={heading} className="flex items-center justify-between gap-2 text-sm font-bold">
        <StageBadge stage={stage} />
        <span className="text-muted tabular-nums">{f.n(count)}</span>
      </h2>
      {members.isLoading ? <Skeleton className="h-24 rounded-lg" /> : null}
      {!members.isLoading && members.items.length === 0 ? (
        <p className="text-muted py-4 text-center text-xs">{t("emptyStage")}</p>
      ) : null}
      <ul className="flex flex-col gap-2">
        {members.items.map((m) => (
          <li key={m.talent_ref}>
            <Card className="flex flex-col gap-2 p-3">
              <MemberCell member={m} />
              {canWrite ? (
                <StageSelect
                  value={m.stage}
                  disabled={pending}
                  label={t("moveTo")}
                  onChange={(next) => onMove([m.talent_ref], next)}
                />
              ) : null}
              <StageHint member={m} />
            </Card>
          </li>
        ))}
      </ul>
      <LoadMore
        hasNext={Boolean(members.hasNextPage)}
        loading={members.isFetchingNextPage}
        onClick={() => members.fetchNextPage()}
      />
    </section>
  );
}

export function StageBoard({
  poolId,
  counts,
  canWrite,
  pending,
  onMove,
}: {
  poolId: string;
  counts: StageCounts;
  canWrite: boolean;
  pending: boolean;
  onMove: (refs: string[], stage: Stage) => void;
}) {
  return (
    <div className="flex gap-3 overflow-x-auto pb-2">
      {STAGES.map((s) => (
        <StageColumn
          key={s}
          poolId={poolId}
          stage={s}
          count={counts[s] ?? 0}
          canWrite={canWrite}
          pending={pending}
          onMove={onMove}
        />
      ))}
    </div>
  );
}
