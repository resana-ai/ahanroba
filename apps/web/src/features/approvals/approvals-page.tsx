"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { EmptyState, Skeleton } from "@resana/ui/feedback";
import { Field } from "@resana/ui/field";
import { Textarea } from "@resana/ui/input";
import { Segmented, SegmentedItem } from "@resana/ui/segmented";
import { useQuery } from "@tanstack/react-query";
import { Check, Mail, MessageSquare, PenLine, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { StatusBadge } from "@/components/data/status-badge";
import { PageHeader } from "@/components/page-header";
import { LintReport, SendWindow } from "@/features/campaigns/preview-panel";
import { Link } from "@/i18n/navigation";
import { api, type Schemas, sendJson } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useMemberName } from "@/lib/members";
import { useAction } from "@/lib/use-api";

type Approval = Schemas["ApprovalOut"];
type Payload = {
  sender?: { name?: string; type?: string; daily_cap?: number };
  steps?: { order: number; channel: string; delay_days: number; subject?: string | null }[];
  audience?: { included: number; excluded: number; excluded_by_reason?: Record<string, number> };
  samples?: { talent_id: string; channel: string; subject?: string | null; body: string }[];
  lint?: Record<string, unknown>;
  send_window?: Record<string, string>;
  estimated_sms_cost?: { amount: number };
  note_for_approver?: string | null;
};
const STATUSES = ["pending", "approved", "rejected", "changes_requested"] as const;

function ApprovalCard({ approval }: { approval: Approval }) {
  const t = useTranslations("approvals");
  const tc = useTranslations("common");
  const tcon = useTranslations("contact");
  const f = useFormat();
  const memberName = useMemberName();
  const [note, setNote] = useState("");
  const [showSamples, setShowSamples] = useState(false);
  const p = approval.payload as Payload;
  const decide = useAction({
    mutationFn: (decision: "approved" | "rejected" | "changes_requested") =>
      sendJson("POST", `/v1/approvals/${approval.approval_id}/decision`, {
        decision,
        note: note.trim() || null,
      }),
    invalidate: [["approvals"], ["campaigns"], ["campaign"]],
    success: t("decided"),
  });
  return (
    <Card className="flex flex-col gap-4 p-5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-muted text-xs">{t(`kind.${approval.kind ?? "campaign_launch"}`)}</p>
          <h2 className="text-lg font-bold">
            {approval.subject_ref ? (
              <Link
                href={`/campaigns/${approval.subject_ref}`}
                className="hover:text-accent hover:underline"
              >
                {approval.title}
              </Link>
            ) : (
              approval.title
            )}
          </h2>
          <p className="text-muted text-xs">
            {t("requestedBy", { name: memberName(approval.requested_by) ?? "" })} ·{" "}
            {f.ago(approval.created_at)}
          </p>
        </div>
        <StatusBadge status={approval.status} namespace="approvals.status" />
      </div>
      {p.audience ? (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="rounded-control bg-success/10 p-3">
            <p className="text-muted text-xs">{t("included")}</p>
            <p className="num text-xl font-bold">{f.n(p.audience.included)}</p>
          </div>
          <div className="rounded-control bg-copper/10 p-3">
            <p className="text-muted text-xs">{t("excluded")}</p>
            <p className="num text-xl font-bold">{f.n(p.audience.excluded)}</p>
          </div>
          <div className="rounded-control bg-surface-2 p-3">
            <p className="text-muted text-xs">{t("steps")}</p>
            <p className="num text-xl font-bold">{f.n(p.steps?.length ?? 0)}</p>
          </div>
          <div className="rounded-control bg-surface-2 p-3">
            <p className="text-muted text-xs">{t("smsCost")}</p>
            <p className="num text-xl font-bold">{f.n(p.estimated_sms_cost?.amount ?? 0)}</p>
          </div>
        </div>
      ) : approval.summary ? (
        <p className="text-sm">{approval.summary}</p>
      ) : null}
      {p.sender ? (
        <p className="text-muted text-sm">
          {t("sender", { name: p.sender.name ?? "", cap: p.sender.daily_cap ?? 0 })}
        </p>
      ) : null}
      {p.send_window ? <SendWindow window={p.send_window} /> : null}
      {p.steps?.length ? (
        <ol className="flex flex-col gap-1 text-sm">
          {p.steps.map((s) => (
            <li key={s.order} className="flex items-center gap-2">
              {s.channel === "sms" ? (
                <MessageSquare className="text-muted size-4" aria-hidden />
              ) : (
                <Mail className="text-muted size-4" aria-hidden />
              )}
              <span className="num font-medium">
                {t("stepLine", { n: s.order, days: s.delay_days })}
              </span>
              {s.subject ? <span className="text-muted truncate">— {s.subject}</span> : null}
            </li>
          ))}
        </ol>
      ) : null}
      {p.lint ? <LintReport lint={p.lint} /> : null}
      {p.note_for_approver ? (
        <p className="rounded-control bg-accent-soft text-accent px-3 py-2 text-sm">
          {tc("quoted", { text: p.note_for_approver })}
        </p>
      ) : null}
      {p.audience?.excluded_by_reason && Object.keys(p.audience.excluded_by_reason).length ? (
        <div className="flex flex-wrap gap-1.5">
          {Object.entries(p.audience.excluded_by_reason).map(([r, n]) => (
            <Badge key={r}>
              {tcon.has(`reason.${r}`) ? tcon(`reason.${r}`) : r}:{" "}
              <span className="num">{f.n(n)}</span>
            </Badge>
          ))}
        </div>
      ) : null}
      {p.samples?.length ? (
        <div>
          <Button
            size="sm"
            variant="ghost"
            onClick={() => setShowSamples(!showSamples)}
            aria-expanded={showSamples}
          >
            {showSamples ? t("hideSamples") : t("showSamples", { count: p.samples.length })}
          </Button>
          {showSamples ? (
            <ul className="mt-2 grid gap-2 lg:grid-cols-2">
              {p.samples.map((s) => (
                <li
                  key={s.talent_id}
                  className="rounded-control border-line bg-surface-2/50 border p-3 text-sm"
                >
                  {s.subject ? <p className="mb-1 font-medium">{s.subject}</p> : null}
                  <p className="line-clamp-[12] whitespace-pre-wrap" dir="auto">
                    {s.body}
                  </p>
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}
      {approval.can_decide ? (
        <div className="border-line flex flex-col gap-3 border-t pt-4">
          <Field label={t("note")} htmlFor={`note-${approval.approval_id}`}>
            <Textarea
              id={`note-${approval.approval_id}`}
              rows={2}
              value={note}
              onChange={(e) => setNote(e.target.value)}
              maxLength={500}
            />
          </Field>
          <div className="flex flex-wrap gap-2">
            <Button
              variant="primary"
              onClick={() => decide.mutate("approved")}
              disabled={decide.isPending}
            >
              <Check aria-hidden />
              {t("approve")}
            </Button>
            <Button
              variant="outline"
              onClick={() => decide.mutate("changes_requested")}
              disabled={decide.isPending}
            >
              <PenLine aria-hidden />
              {t("requestChanges")}
            </Button>
            <Button
              variant="ghost"
              className="text-danger"
              onClick={() => decide.mutate("rejected")}
              disabled={decide.isPending}
            >
              <X aria-hidden />
              {t("reject")}
            </Button>
          </div>
        </div>
      ) : approval.status === "pending" ? (
        <p className="text-muted text-xs">{t("cannotDecide")}</p>
      ) : null}
    </Card>
  );
}

export function ApprovalsPage() {
  const t = useTranslations("approvals");
  const [status, setStatus] = useState<(typeof STATUSES)[number]>("pending");
  const list = useQuery({
    queryKey: ["approvals", status],
    queryFn: async () =>
      (await api.GET("/v1/approvals", { params: { query: { status } } })).data ?? [],
    refetchInterval: 30_000,
  });
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      <Segmented
        aria-label={t("title")}
        value={status}
        onValueChange={(v) => setStatus(v as (typeof STATUSES)[number])}
        className="mb-4"
      >
        {STATUSES.map((s) => (
          <SegmentedItem key={s} value={s}>
            {t(`status.${s}`)}
          </SegmentedItem>
        ))}
      </Segmented>
      {list.isLoading ? <Skeleton className="rounded-card h-64" /> : null}
      {list.data?.length === 0 ? (
        <EmptyState art="inbox" title={status === "pending" ? t("empty") : t("emptyOther")} />
      ) : null}
      <div className="grid gap-4 xl:grid-cols-2">
        {list.data?.map((a) => (
          <ApprovalCard key={a.approval_id} approval={a} />
        ))}
      </div>
    </>
  );
}
