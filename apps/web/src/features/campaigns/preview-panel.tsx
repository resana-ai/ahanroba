"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { cn } from "@resana/ui/cn";
import { Skeleton, Stat } from "@resana/ui/feedback";
import { Textarea } from "@resana/ui/input";
import { SectionTitle } from "@resana/ui/section-title";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  CircleHelp,
  Clock,
  Mail,
  MessageSquare,
  Pencil,
  RefreshCw,
  Sparkles,
  X,
  XCircle,
} from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { type Schemas, sendJson } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useAction } from "@/lib/use-api";

type Preview = Schemas["PreviewOut"];
type Sample = Schemas["SampleMessage"];
type Violation = { kind: string; term?: string | null; severity?: string };

export function LintReport({ lint }: { lint: Record<string, unknown> }) {
  const t = useTranslations("campaigns.lint");
  const tc = useTranslations("common");
  const tsens = useTranslations("sensitive");
  const violations = (Array.isArray(lint.violations) ? lint.violations : []) as Violation[];
  const passed = Boolean(lint.passed);
  return (
    <div
      className={cn(
        "rounded-control flex flex-col gap-2 border p-3",
        passed ? "border-success/30 bg-success/5" : "border-red-copper/30 bg-red-copper/5",
      )}
    >
      <p className="flex items-center gap-2 text-sm font-bold">
        {passed ? (
          <CheckCircle2 className="text-success size-4" aria-hidden />
        ) : (
          <XCircle className="text-danger size-4" aria-hidden />
        )}
        {passed ? t("passed") : t("failed")}
      </p>
      {violations.length ? (
        <ul className="flex flex-col gap-1 text-sm">
          {violations.map((v, i) => (
            <li key={`${v.kind}-${i}`} className="flex items-start gap-2">
              <AlertTriangle
                className={cn(
                  "mt-0.5 size-3.5 shrink-0",
                  v.severity === "warning" ? "text-copper" : "text-danger",
                )}
                aria-hidden
              />
              <span>
                {t.has(`kind.${v.kind}`) ? t(`kind.${v.kind}`) : v.kind}
                {v.term ? (
                  <span className="text-muted ms-1">
                    {tc("quoted", {
                      text: v.kind === "sensitive" && tsens.has(v.term) ? tsens(v.term) : v.term,
                    })}
                  </span>
                ) : null}
              </span>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

export function SendWindow({ window: w }: { window: Record<string, string> }) {
  const t = useTranslations("campaigns.window");
  const f = useFormat();
  const days = (w.closed_weekdays ?? "").split(",").filter(Boolean);
  return (
    <p className="text-muted flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
      <Clock className="size-3.5" aria-hidden />
      <span className="num">{t("hours", { hours: f.digits(w.hours ?? "") })}</span>
      {days.length ? (
        <span>{t("closed", { days: f.list(days.map((d) => t(`day.${d}`))) })}</span>
      ) : null}
      {w.skip_holidays === "true" ? <span>{t("holidays")}</span> : null}
    </p>
  );
}

function SampleCard({
  sample,
  campaignId,
  editable,
}: {
  sample: Sample;
  campaignId: string;
  editable: boolean;
}) {
  const t = useTranslations("campaigns.preview");
  const tc = useTranslations("common");
  const [editing, setEditing] = useState(false);
  const [line, setLine] = useState(sample.personal_line);
  const save = useAction({
    mutationFn: () =>
      sendJson("POST", `/v1/campaigns/${campaignId}/personal-lines`, {
        talent_id: sample.talent_id,
        personal_line: line.trim(),
      }),
    invalidate: [["campaign-preview", campaignId]],
    success: t("lineSaved"),
    onSuccess: () => setEditing(false),
  });
  const Icon = sample.channel === "sms" ? MessageSquare : Mail;
  return (
    <Card className="flex flex-col gap-3 p-4">
      <div className="flex items-center justify-between gap-2">
        <p className="flex items-center gap-2 text-sm font-bold">
          <Icon className="text-accent size-4" aria-hidden />
          {sample.display_name ?? "—"}
        </p>
        <Badge
          tone={
            sample.personal_line_source === "model"
              ? "violet"
              : sample.personal_line_source === "edited"
                ? "success"
                : "neutral"
          }
        >
          {sample.personal_line_source === "model" ? <Sparkles aria-hidden /> : null}
          {t.has(`source.${sample.personal_line_source}`)
            ? t(`source.${sample.personal_line_source}`)
            : sample.personal_line_source}
        </Badge>
      </div>
      {sample.subject ? <p className="text-sm font-medium">{sample.subject}</p> : null}
      <div
        dir="auto"
        tabIndex={0}
        role="region"
        aria-label={t("messageOf", { name: sample.display_name ?? "" })}
        className="rounded-control border-line bg-surface-2/50 max-h-72 overflow-y-auto border p-3 text-sm leading-7 whitespace-pre-wrap"
      >
        {sample.body}
      </div>
      {editable ? (
        editing ? (
          <div className="flex flex-col gap-2">
            <label htmlFor={`line-${sample.talent_id}`} className="text-xs font-medium">
              {t("personalLine")}
            </label>
            <Textarea
              id={`line-${sample.talent_id}`}
              rows={2}
              value={line}
              onChange={(e) => setLine(e.target.value)}
              maxLength={500}
            />
            <div className="flex justify-end gap-2">
              <Button size="sm" variant="ghost" onClick={() => setEditing(false)}>
                <X aria-hidden />
                {tc("cancel")}
              </Button>
              <Button
                size="sm"
                variant="primary"
                onClick={() => save.mutate(undefined)}
                disabled={save.isPending}
              >
                <Check aria-hidden />
                {tc("save")}
              </Button>
            </div>
          </div>
        ) : (
          <Button size="sm" variant="ghost" className="w-fit" onClick={() => setEditing(true)}>
            <Pencil aria-hidden />
            {t("editLine")}
          </Button>
        )
      ) : null}
    </Card>
  );
}

export function PreviewPanel({
  campaignId,
  editable,
  preview,
  loading,
  onRefresh,
}: {
  campaignId: string;
  editable: boolean;
  preview: Preview | undefined;
  loading: boolean;
  onRefresh: () => void;
}) {
  const t = useTranslations("campaigns.preview");
  const tcon = useTranslations("contact.reason");
  const f = useFormat();
  if (loading && !preview) {
    return (
      <div className="flex flex-col gap-3">
        <Skeleton className="rounded-card h-28" />
        <Skeleton className="rounded-card h-64" />
      </div>
    );
  }
  if (!preview) {
    return (
      <div className="flex justify-center py-10">
        <Button variant="primary" onClick={onRefresh}>
          <RefreshCw aria-hidden />
          {t("run")}
        </Button>
      </div>
    );
  }
  const reasons = Object.entries(preview.audience.excluded_by_reason).sort((a, b) => b[1] - a[1]);
  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <SendWindow window={preview.send_window} />
        <Button size="sm" variant="outline" onClick={onRefresh} disabled={loading}>
          <RefreshCw className={cn(loading && "animate-spin")} aria-hidden />
          {t("refresh")}
        </Button>
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        <Stat label={t("included")} value={f.n(preview.audience.included)} accent="success" />
        <Stat label={t("excluded")} value={f.n(preview.audience.excluded)} accent="copper" />
        <Stat
          label={t("smsCost")}
          value={f.n(preview.estimated_sms_cost.amount)}
          hint={t("rial")}
          accent="sky"
        />
      </div>
      {reasons.length ? (
        <Card>
          <CardHeader>
            <CardTitle icon={<CircleHelp aria-hidden />}>{t("whyExcluded")}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-2">
            {reasons.map(([reason, count]) => (
              <div key={reason} className="flex flex-col gap-1">
                <div className="flex items-center justify-between gap-2 text-sm">
                  <span>{tcon.has(reason) ? tcon(reason) : reason}</span>
                  <span className="num font-bold">{f.n(count)}</span>
                </div>
                <div className="bg-surface-2 h-1.5 overflow-hidden rounded-full" aria-hidden>
                  <div
                    className="bg-copper h-full rounded-full"
                    style={{
                      width: `${Math.round((count / Math.max(preview.audience.excluded, 1)) * 100)}%`,
                    }}
                  />
                </div>
              </div>
            ))}
            {preview.excluded.length ? (
              <details className="mt-2 text-sm">
                <summary className="text-accent cursor-pointer">
                  {t("showExcluded", { count: preview.excluded.length })}
                </summary>
                <ul className="mt-2 flex flex-col gap-1">
                  {preview.excluded.map((p) => (
                    <li
                      key={p.talent_id}
                      className="flex items-center justify-between gap-2 text-xs"
                    >
                      <span>{p.display_name ?? p.talent_id}</span>
                      <span className="text-muted">
                        {tcon.has(p.reason) ? tcon(p.reason) : p.reason}
                      </span>
                    </li>
                  ))}
                </ul>
              </details>
            ) : null}
          </CardContent>
        </Card>
      ) : null}
      <LintReport lint={preview.lint} />
      {!preview.personalization_available ? (
        <p className="rounded-control bg-copper/10 text-copper-700 dark:text-copper px-3 py-2 text-xs">
          {t("aiUnavailable")}
        </p>
      ) : null}
      <section className="flex flex-col gap-3">
        <SectionTitle as="h3" className="text-sm font-bold">
          {t("samples", { count: preview.samples.length })}
        </SectionTitle>
        <div className="grid gap-3 xl:grid-cols-2">
          {preview.samples.map((s) => (
            <SampleCard key={s.talent_id} sample={s} campaignId={campaignId} editable={editable} />
          ))}
        </div>
      </section>
    </div>
  );
}
