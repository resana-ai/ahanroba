"use client";

import { Badge } from "@resana/ui/badge";
import { Button, buttonVariants } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { cn } from "@resana/ui/cn";
import { EmptyState, ErrorState, Progress, Skeleton, Stat } from "@resana/ui/feedback";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@resana/ui/select";
import { Table, Td, Th, THead, Tr } from "@resana/ui/table";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowRight,
  Ban,
  Check,
  Download,
  EyeOff,
  FileText,
  Lock,
  RotateCcw,
  Sparkles,
  UploadCloud,
  Users,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useRef, useState } from "react";

import { Confirm } from "@/components/data/confirm";
import { StatusBadge } from "@/components/data/status-badge";
import { Link } from "@/i18n/navigation";
import { ApiError, getJson, type Schemas, sendJson } from "@/lib/api/client";
import { useEventStream } from "@/lib/event-stream";
import { fileSize, sha256Hex } from "@/lib/files";
import { useFormat } from "@/lib/format";
import { useMemberName } from "@/lib/members";
import { useAction, useProblemToast } from "@/lib/use-api";

import { stageFraction } from "./progress";
import { uploadFile } from "./upload";

type Batch = Schemas["ImportOut"];
type Proposal = {
  mapping?: Record<string, { field: string; confidence?: number; reason?: string }>;
  sensitive_columns?: string[];
  degraded?: boolean;
};

const FIELDS = [
  "full_name",
  "first_name",
  "last_name",
  "email",
  "phone",
  "headline",
  "city",
  "experience_years",
  "skills",
  "current_company",
  "industry",
  "resume_date",
  "linkedin_url",
  "notes",
  "remote_ok",
  "do_not_import",
] as const;
const STAGES = [
  "uploading",
  "mapping",
  "processing",
  "ready_to_commit",
  "committing",
  "committed",
] as const;
const LIVE = new Set(["uploading", "processing", "committing"]);
const OPEN = new Set(["uploading", "mapping", "processing", "ready_to_commit"]);

function Stages({ status }: { status: string }) {
  const t = useTranslations("imports.stage");
  const current = STAGES.indexOf(status as (typeof STAGES)[number]);
  return (
    <ol className="flex flex-wrap items-center gap-2" aria-label={t("label")}>
      {STAGES.map((s, i) => {
        const done = current > i || status === "committed";
        const active = current === i && status !== "committed";
        return (
          <li key={s} className="flex items-center gap-2">
            <span
              aria-current={active ? "step" : undefined}
              className={cn(
                "flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium",
                done && "border-success/30 bg-success/10 text-success-700 dark:text-success-300",
                active && "bg-flow rtl:bg-flow-rtl border-transparent text-white",
                !done && !active && "border-line text-muted",
              )}
            >
              {done ? <Check className="size-3" aria-hidden /> : null}
              {t(s)}
            </span>
            {i < STAGES.length - 1 ? <span aria-hidden className="bg-line h-px w-4" /> : null}
          </li>
        );
      })}
    </ol>
  );
}

function MappingEditor({ batch }: { batch: Batch }) {
  const t = useTranslations("imports.mapping");
  const tsens = useTranslations("sensitive");
  const f = useFormat();
  const proposal = (batch.mapping_proposal ?? {}) as Proposal;
  const sensitive = new Set(proposal.sensitive_columns ?? batch.dropped_columns);
  const headers = batch.preview_rows?.[0]?.map(String) ?? Object.keys(proposal.mapping ?? {});
  const rows = (batch.preview_rows ?? []).slice(1);
  const [mapping, setMapping] = useState<Record<string, string>>(() =>
    Object.fromEntries(
      headers.map((h) => [
        h,
        sensitive.has(h)
          ? "do_not_import"
          : (batch.mapping?.[h] ?? proposal.mapping?.[h]?.field ?? "do_not_import"),
      ]),
    ),
  );
  const save = useAction({
    mutationFn: () => sendJson<Batch>("PUT", `/v1/imports/${batch.id}/mapping`, { mapping }),
    invalidate: [["import", batch.id], ["imports"]],
    success: t("saved"),
  });
  const mapped = Object.values(mapping).filter((f) => f !== "do_not_import").length;
  const hasIdentity = Object.values(mapping).some((f) =>
    ["full_name", "first_name", "email", "phone"].includes(f),
  );
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Sparkles className="text-violet size-4" aria-hidden />
          {t("title")}
        </CardTitle>
        <p className="text-muted text-sm">{proposal.degraded ? t("degraded") : t("hint")}</p>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {sensitive.size ? (
          <p className="rounded-control border-copper/30 bg-copper/10 text-copper-700 dark:text-copper flex items-start gap-2 border px-3 py-2 text-xs">
            <Lock className="mt-0.5 size-3.5 shrink-0" aria-hidden />
            {t("sensitiveNote", { columns: f.list([...sensitive]) })}
          </p>
        ) : null}
        <div className="rounded-control border-line overflow-x-auto border">
          <Table>
            <THead>
              <tr>
                {headers.map((h) => (
                  <Th key={h} className="min-w-44 align-top">
                    <div className="flex flex-col gap-2 py-1">
                      <span className="text-fg font-bold">{h}</span>
                      {sensitive.has(h) ? (
                        <Badge tone="danger" className="w-fit">
                          <EyeOff aria-hidden />
                          {t("sensitiveLocked")}
                        </Badge>
                      ) : (
                        <Select
                          value={mapping[h] ?? "do_not_import"}
                          onValueChange={(v) => setMapping({ ...mapping, [h]: v })}
                        >
                          <SelectTrigger
                            aria-label={t("mapColumn", { column: h })}
                            className="h-8 text-xs"
                          >
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent>
                            {FIELDS.map((f) => (
                              <SelectItem key={f} value={f}>
                                {t(`field.${f}`)}
                              </SelectItem>
                            ))}
                          </SelectContent>
                        </Select>
                      )}
                      {!sensitive.has(h) && proposal.mapping?.[h]?.confidence != null ? (
                        <span className="num text-muted text-[0.7rem] font-normal">
                          {t("confidence", {
                            value: Math.round((proposal.mapping[h]?.confidence ?? 0) * 100),
                          })}
                        </span>
                      ) : null}
                    </div>
                  </Th>
                ))}
              </tr>
            </THead>
            <tbody>
              {rows.map((row, i) => (
                <Tr key={i}>
                  {headers.map((h, j) => (
                    <Td
                      key={h}
                      className={cn(
                        "max-w-56 truncate text-xs",
                        (sensitive.has(h) || mapping[h] === "do_not_import") &&
                          "text-muted line-through",
                      )}
                      dir="auto"
                    >
                      {String(row[j] ?? "")}
                    </Td>
                  ))}
                </Tr>
              ))}
            </tbody>
          </Table>
        </div>
        <p className="text-muted text-xs">{t("previewRows", { count: rows.length })}</p>
        {!hasIdentity ? <p className="text-danger text-sm">{t("needIdentity")}</p> : null}
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="num text-muted text-sm">{t("mappedCount", { count: mapped })}</span>
          <Button
            variant="primary"
            onClick={() => save.mutate(undefined)}
            disabled={!hasIdentity || save.isPending}
          >
            <Check aria-hidden />
            {t("confirm")}
          </Button>
        </div>
        {sensitive.size ? (
          <p className="text-muted text-xs">
            {t("sensitiveTypes")}{" "}
            {f.list(
              [
                "age",
                "birth_date",
                "gender",
                "marital_status",
                "religion",
                "military_service",
                "photo",
              ].map((k) => tsens(k)),
            )}
          </p>
        ) : null}
      </CardContent>
    </Card>
  );
}

function ResumeUpload({ batch }: { batch: Batch }) {
  const t = useTranslations("imports");
  const locale = useLocale() as "fa" | "en";
  const client = useQueryClient();
  const onProblem = useProblemToast();
  const input = useRef<HTMLInputElement>(null);
  const [progress, setProgress] = useState<Record<string, number>>({});
  const [busy, setBusy] = useState(false);
  const pending = batch.files.filter((f) => f.status === "pending");
  const run = async (files: FileList | null) => {
    if (!files?.length) return;
    setBusy(true);
    try {
      const chosen = [...files];
      const specs = await Promise.all(
        chosen.map(async (file) => ({
          name: file.name,
          size: file.size,
          content_type: file.type || null,
          sha256: await sha256Hex(file),
        })),
      );
      const plan = await sendJson<Schemas["UploadPlan"]>("POST", `/v1/imports/${batch.id}/files`, {
        files: specs,
      });
      const controller = new AbortController();
      for (const instruction of plan.files) {
        const file = chosen.find((f) => f.name === instruction.name);
        if (!file) continue;
        await uploadFile(
          batch.id,
          instruction,
          file,
          (fraction) => setProgress((p) => ({ ...p, [file.name]: fraction })),
          controller.signal,
        );
      }
      await client.invalidateQueries({ queryKey: ["import", batch.id] });
    } catch (error) {
      onProblem(error);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card>
      <CardHeader>
        <CardTitle icon={<FileText aria-hidden />}>{t("resumeTitle")}</CardTitle>
        <p className="text-muted text-sm">{t("resumeHint")}</p>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <ul className="flex flex-col gap-2">
          {batch.files.map((f) => (
            <li key={f.id} className="flex flex-col gap-1 text-sm">
              <span className="flex items-center justify-between gap-2">
                <span className="latin truncate" dir="ltr">
                  {f.filename}
                </span>
                <span className="num text-muted shrink-0 text-xs">
                  {t("fileSize", fileSize(f.size, locale))} ·{" "}
                  {t.has(`fileStatus.${f.status}`) ? t(`fileStatus.${f.status}`) : f.status}
                </span>
              </span>
              {progress[f.filename] != null ? (
                <Progress
                  value={Math.round((progress[f.filename] ?? 0) * 100)}
                  label={f.filename}
                />
              ) : null}
            </li>
          ))}
        </ul>
        {pending.length ? (
          <>
            <input
              ref={input}
              type="file"
              multiple
              className="sr-only"
              id="resume-files"
              tabIndex={-1}
              aria-label={t("resumeCta")}
              onChange={(e) => run(e.target.files)}
            />
            <Button
              variant="primary"
              className="w-fit"
              onClick={() => input.current?.click()}
              disabled={busy}
            >
              <UploadCloud aria-hidden />
              {busy ? t("uploading") : t("resumeCta")}
            </Button>
          </>
        ) : null}
      </CardContent>
    </Card>
  );
}

function StatsGrid({ batch }: { batch: Batch }) {
  const t = useTranslations("imports.stats");
  const f = useFormat();
  const keys =
    batch.status === "committed" || batch.status === "reverted"
      ? [
          "created",
          "merged",
          "failed",
          "unknown_basis",
          "duplicates_in_batch",
          "sensitive_columns_dropped",
        ]
      : [
          "rows_total",
          "valid",
          "will_create",
          "will_merge",
          "duplicates_in_batch",
          "invalid",
          "invalid_contacts",
          "sensitive_lines_removed",
        ];
  const present = keys.filter((k) => batch.stats[k] !== undefined);
  if (!present.length) return null;
  return (
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      {present.map((k) => (
        <Stat
          key={k}
          label={t(k)}
          value={f.n(batch.stats[k] ?? 0)}
          accent={
            ["created", "valid", "will_create"].includes(k)
              ? "success"
              : ["merged", "will_merge"].includes(k)
                ? "violet"
                : ["failed", "invalid", "unknown_basis"].includes(k)
                  ? "copper"
                  : "sky"
          }
        />
      ))}
    </div>
  );
}

function ErrorsCard({ batch }: { batch: Batch }) {
  const t = useTranslations("imports.errors");
  const f = useFormat();
  const download = useAction({
    mutationFn: async () =>
      (await getJson<Schemas["ErrorsOut"]>(`/v1/imports/${batch.id}/errors`)).data,
    onSuccess: (out) => {
      if (out.url) window.open(out.url, "_blank", "noopener,noreferrer");
    },
  });
  if (!batch.error_summary.length) return null;
  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between gap-2">
        <CardTitle>{t("title")}</CardTitle>
        <Button
          size="sm"
          variant="outline"
          onClick={() => download.mutate(undefined)}
          disabled={download.isPending}
        >
          <Download aria-hidden />
          {t("download")}
        </Button>
      </CardHeader>
      <CardContent>
        <ul className="flex flex-col gap-2">
          {batch.error_summary.map((e) => {
            const reason = String(e.reason);
            return (
              <li key={reason} className="flex items-center justify-between gap-2 text-sm">
                <span>{t.has(`reason.${reason}`) ? t(`reason.${reason}`) : reason}</span>
                <Badge tone={reason === "infected" ? "danger" : "copper"}>
                  <span className="num">{f.n(Number(e.count ?? 0))}</span>
                </Badge>
              </li>
            );
          })}
        </ul>
      </CardContent>
    </Card>
  );
}

export function ImportDetail({ id }: { id: string }) {
  const t = useTranslations("imports");
  const tc = useTranslations("common");
  const tsrc = useTranslations("source");
  const tb = useTranslations("basis");
  const f = useFormat();
  const client = useQueryClient();
  const memberName = useMemberName();
  const [confirm, setConfirm] = useState<null | "commit" | "cancel" | "revert">(null);
  const query = useQuery({
    queryKey: ["import", id],
    queryFn: async () => (await getJson<Batch>(`/v1/imports/${id}`)).data,
    retry: false,
  });
  const batch = query.data;
  useEventStream(
    batch && LIVE.has(batch.status) ? `/api/v1/imports/${id}/events` : null,
    (event) => {
      client.setQueryData<Batch>(["import", id], (prev) =>
        prev
          ? {
              ...prev,
              status: event.status,
              progress: event.progress ?? prev.progress,
              stats: (event.stats as Record<string, number> | null) ?? prev.stats,
            }
          : prev,
      );
      if (event.status !== batch?.status) client.invalidateQueries({ queryKey: ["import", id] });
    },
    () => client.invalidateQueries({ queryKey: ["import", id] }),
  );
  const act = useAction({
    mutationFn: (action: "commit" | "cancel" | "revert") =>
      sendJson("POST", `/v1/imports/${id}/${action}`),
    invalidate: [["import", id], ["imports"], ["talent"]],
    onSuccess: () => setConfirm(null),
  });
  if (query.isLoading) return <Skeleton className="rounded-card h-96" />;
  if (query.error instanceof ApiError && query.error.status === 404) {
    return (
      <EmptyState
        art="document"
        title={t("notFound")}
        action={
          <Link href="/imports" className={buttonVariants({ variant: "outline" })}>
            {t("back")}
          </Link>
        }
      />
    );
  }
  if (!batch)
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
  const fraction = stageFraction(batch.status, batch.progress);
  const declared = batch.declared_basis as {
    lawful_basis?: string;
    source_description?: string;
    collected_from?: string;
    collected_to?: string;
  };
  const canRevert =
    batch.status === "committed" && batch.revert_until && new Date(batch.revert_until) > new Date();
  return (
    <div className="flex flex-col gap-5">
      <Link
        href="/imports"
        className="text-muted hover:text-fg inline-flex w-fit items-center gap-1 text-sm"
      >
        <ArrowRight className="size-4 ltr:rotate-180" aria-hidden />
        {t("back")}
      </Link>
      <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div className="flex min-w-0 flex-col gap-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={batch.status} namespace="imports.status" />
            <Badge tone="violet">
              {tsrc.has(batch.source_type) ? tsrc(batch.source_type) : batch.source_type}
            </Badge>
            {declared.lawful_basis ? (
              <Badge tone={declared.lawful_basis === "unknown" ? "danger" : "success"}>
                {tb(declared.lawful_basis)}
              </Badge>
            ) : null}
          </div>
          <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">
            {batch.name || t("untitled")}
          </h1>
          <p className="text-muted text-sm">
            {declared.source_description} · {memberName(batch.created_by) ?? ""} ·{" "}
            {f.date(batch.created_at, true)}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {batch.status === "ready_to_commit" ? (
            <Button variant="primary" onClick={() => setConfirm("commit")}>
              <Check aria-hidden />
              {t("commit")}
            </Button>
          ) : null}
          {batch.status === "committed" ? (
            <Link href="/talent" className={buttonVariants({ variant: "primary" })}>
              <Users aria-hidden />
              {t("openBank")}
            </Link>
          ) : null}
          {canRevert ? (
            <Button variant="outline" onClick={() => setConfirm("revert")}>
              <RotateCcw aria-hidden />
              {t("revert")}
            </Button>
          ) : null}
          {OPEN.has(batch.status) ? (
            <Button variant="ghost" className="text-danger" onClick={() => setConfirm("cancel")}>
              <Ban aria-hidden />
              {t("cancel")}
            </Button>
          ) : null}
        </div>
      </div>
      <Stages status={batch.status} />
      {fraction !== null ? (
        <Card className="flex flex-col gap-2 p-5" aria-live="polite">
          <p className="text-sm font-medium">{t(`stage.${batch.status}`)}</p>
          <Progress value={Math.round(fraction * 100)} label={t(`stage.${batch.status}`)} />
          <p className="num text-muted text-xs">
            {t("percent", { value: Math.round(fraction * 100) })}
          </p>
        </Card>
      ) : null}
      {batch.status === "failed" ? (
        <p className="rounded-control border-red-copper/30 bg-red-copper/10 text-danger border px-3 py-2 text-sm">
          {t("failedBody")}
        </p>
      ) : null}
      {batch.status === "uploading" ? <ResumeUpload batch={batch} /> : null}
      {batch.status === "mapping" ? (
        batch.preview_rows ? (
          <MappingEditor key={batch.version} batch={batch} />
        ) : (
          <Skeleton className="rounded-card h-64" />
        )
      ) : null}
      <StatsGrid batch={batch} />
      {batch.dropped_columns.length && batch.status !== "mapping" ? (
        <p className="text-muted flex items-center gap-2 text-xs">
          <EyeOff className="size-3.5" aria-hidden />
          {t("droppedColumns", { columns: f.list(batch.dropped_columns) })}
        </p>
      ) : null}
      <ErrorsCard batch={batch} />
      {canRevert && batch.revert_until ? (
        <p className="text-muted text-xs">
          {t("revertUntil", { date: f.date(batch.revert_until, true) })}
        </p>
      ) : null}
      <Confirm
        open={confirm === "commit"}
        onOpenChange={() => setConfirm(null)}
        title={t("commitTitle")}
        description={t("commitBody", {
          create: batch.stats.will_create ?? 0,
          merge: batch.stats.will_merge ?? 0,
        })}
        confirmLabel={t("commit")}
        pending={act.isPending}
        onConfirm={() => act.mutate("commit")}
      />
      <Confirm
        open={confirm === "cancel"}
        onOpenChange={() => setConfirm(null)}
        title={t("cancelTitle")}
        description={t("cancelBody")}
        confirmLabel={t("cancel")}
        danger
        pending={act.isPending}
        onConfirm={() => act.mutate("cancel")}
      />
      <Confirm
        open={confirm === "revert"}
        onOpenChange={() => setConfirm(null)}
        title={t("revertTitle")}
        description={t("revertBody")}
        confirmLabel={t("revert")}
        danger
        pending={act.isPending}
        onConfirm={() => act.mutate("revert")}
      />
    </div>
  );
}
