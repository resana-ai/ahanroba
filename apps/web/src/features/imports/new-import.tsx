"use client";

import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { cn } from "@resana/ui/cn";
import { Progress } from "@resana/ui/feedback";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@resana/ui/select";
import { Checkbox } from "@resana/ui/toggles";
import {
  CheckCircle2,
  FileText,
  ShieldCheck,
  Trash2,
  Upload,
  UploadCloud,
  X,
  XCircle,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { type DragEvent, type FormEvent, useRef, useState } from "react";

import { DateField } from "@/components/date-field";
import { PageHeader } from "@/components/page-header";
import { useRouter } from "@/i18n/navigation";
import { ApiError, type Schemas, sendJson } from "@/lib/api/client";
import { fileSize, sha256Hex } from "@/lib/files";
import { useProblemToast } from "@/lib/use-api";

import { uploadFile } from "./upload";

const SOURCES = ["cv_upload", "spreadsheet", "ats_export", "referral", "kadr"] as const;
const BASES = [
  "candidate_submitted",
  "applied_to_org",
  "referral_with_consent",
  "explicit_consent",
  "unknown",
] as const;
const ACCEPT =
  ".zip,.pdf,.doc,.docx,.rtf,.odt,.txt,.png,.jpg,.jpeg,.tif,.tiff,.xlsx,.xls,.csv,.json";
const MAX_FILE = 2 * 1024 ** 3;

type Item = {
  file: File;
  progress: number;
  state: "waiting" | "hashing" | "uploading" | "done" | "failed";
};

export function NewImport() {
  const t = useTranslations("imports");
  const tsrc = useTranslations("source");
  const tb = useTranslations("basis");
  const tc = useTranslations("common");
  const locale = useLocale() as "fa" | "en";
  const router = useRouter();
  const onProblem = useProblemToast();
  const input = useRef<HTMLInputElement>(null);
  const abort = useRef<AbortController | null>(null);
  const [name, setName] = useState("");
  const [source, setSource] = useState<(typeof SOURCES)[number]>("cv_upload");
  const [basis, setBasis] = useState<(typeof BASES)[number]>("candidate_submitted");
  const [description, setDescription] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [attest, setAttest] = useState(false);
  const [items, setItems] = useState<Item[]>([]);
  const [dragging, setDragging] = useState(false);
  const [running, setRunning] = useState(false);
  const add = (files: FileList | null) => {
    if (!files) return;
    const next = [...files].filter(
      (file) =>
        file.size > 0 &&
        file.size <= MAX_FILE &&
        !items.some((i) => i.file.name === file.name && i.file.size === file.size),
    );
    setItems((prev) =>
      [...prev, ...next.map((file) => ({ file, progress: 0, state: "waiting" as const }))].slice(
        0,
        50,
      ),
    );
  };
  const update = (index: number, patch: Partial<Item>) =>
    setItems((prev) => prev.map((item, i) => (i === index ? { ...item, ...patch } : item)));
  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setDragging(false);
    add(e.dataTransfer.files);
  };
  const ready =
    items.length > 0 && attest && description.trim().length >= 3 && (!from || !to || from <= to);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!ready || running) return;
    setRunning(true);
    const controller = new AbortController();
    abort.current = controller;
    try {
      const specs = [];
      for (const [index, item] of items.entries()) {
        update(index, { state: "hashing" });
        specs.push({
          name: item.file.name,
          size: item.file.size,
          content_type: item.file.type || null,
          sha256: await sha256Hex(item.file),
        });
        update(index, { state: "waiting" });
      }
      const created = await sendJson<Schemas["ImportCreated"]>("POST", "/v1/imports", {
        name: name.trim() || null,
        declared_basis: {
          lawful_basis: basis,
          source_type: source,
          collected_from: from || null,
          collected_to: to || null,
          source_description: description.trim(),
        },
        attestation: { not_purchased_or_scraped: true },
        files: specs,
      });
      for (const instruction of created.upload.files) {
        const index = items.findIndex((i) => i.file.name === instruction.name);
        const item = items[index];
        if (!item) continue;
        update(index, { state: "uploading" });
        try {
          await uploadFile(
            created.id,
            instruction,
            item.file,
            (fraction) => update(index, { progress: fraction }),
            controller.signal,
          );
          update(index, { state: "done", progress: 1 });
        } catch (error) {
          update(index, { state: "failed" });
          if (error instanceof ApiError) onProblem(error);
        }
      }
      router.push(`/imports/${created.id}`);
    } catch (error) {
      if (!(error instanceof DOMException && error.name === "AbortError")) onProblem(error);
      setRunning(false);
    }
  };
  const total = items.reduce((sum, i) => sum + i.file.size, 0);
  const uploaded = items.reduce((sum, i) => sum + i.file.size * i.progress, 0);
  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-5">
      <PageHeader title={t("newTitle")} description={t("newDescription")} />
      <form onSubmit={submit} className="flex flex-col gap-5">
        <Card className="flex flex-col gap-4 p-5 sm:p-6">
          <h2 className="flex items-center gap-2 text-base font-bold">
            <ShieldCheck className="text-accent size-5" aria-hidden />
            {t("provenanceTitle")}
          </h2>
          <p className="text-muted text-sm">{t("provenanceHint")}</p>
          <Field label={t("name")} htmlFor="imp-name">
            <Input
              id="imp-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder={t("namePlaceholder")}
              maxLength={200}
              disabled={running}
            />
          </Field>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label={t("source")} htmlFor="imp-source" required>
              <Select
                value={source}
                onValueChange={(v) => setSource(v as typeof source)}
                disabled={running}
              >
                <SelectTrigger id="imp-source">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {SOURCES.map((s) => (
                    <SelectItem key={s} value={s}>
                      {tsrc(s)}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Field>
            <Field
              label={t("basis")}
              htmlFor="imp-basis"
              required
              hint={basis === "unknown" ? t("unknownHint") : undefined}
            >
              <Select
                value={basis}
                onValueChange={(v) => setBasis(v as typeof basis)}
                disabled={running}
              >
                <SelectTrigger id="imp-basis">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {BASES.map((b) => (
                    <SelectItem key={b} value={b}>
                      {tb(b)}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Field>
          </div>
          <Field
            label={t("sourceDescription")}
            htmlFor="imp-desc"
            hint={t("sourceDescriptionHint")}
            required
          >
            <Textarea
              id="imp-desc"
              rows={2}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              maxLength={500}
              disabled={running}
              required
            />
          </Field>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label={t("collectedFrom")} htmlFor="imp-from">
              <DateField id="imp-from" value={from} onChange={setFrom} disabled={running} />
            </Field>
            <Field
              label={t("collectedTo")}
              htmlFor="imp-to"
              error={from && to && from > to ? t("rangeError") : undefined}
            >
              <DateField id="imp-to" value={to} onChange={setTo} disabled={running} />
            </Field>
          </div>
          <label className="rounded-control border-line bg-surface-2/50 flex items-start gap-3 border p-3 text-sm">
            <Checkbox
              checked={attest}
              onCheckedChange={(v) => setAttest(v === true)}
              disabled={running}
              className="mt-0.5"
            />
            <span>
              <span className="font-bold">{t("attestTitle")}</span>
              <span className="text-muted block text-xs">{t("attestBody")}</span>
            </span>
          </label>
        </Card>
        <Card className="flex flex-col gap-4 p-5 sm:p-6">
          <h2 className="flex items-center gap-2 text-base font-bold">
            <UploadCloud className="text-accent size-5" aria-hidden />
            {t("filesTitle")}
          </h2>
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={onDrop}
            className={cn(
              "rounded-card border-line flex flex-col items-center gap-3 border-2 border-dashed px-6 py-10 text-center transition",
              dragging && "border-accent bg-accent-soft",
            )}
          >
            <UploadCloud className="text-muted size-10" aria-hidden />
            <p className="text-sm font-medium">{t("dropHere")}</p>
            <p className="text-muted text-xs">{t("formats")}</p>
            <input
              ref={input}
              id="imp-files"
              type="file"
              multiple
              accept={ACCEPT}
              className="sr-only"
              tabIndex={-1}
              aria-label={t("chooseFiles")}
              onChange={(e) => add(e.target.files)}
              disabled={running}
            />
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => input.current?.click()}
              disabled={running}
            >
              <Upload aria-hidden />
              {t("chooseFiles")}
            </Button>
          </div>
          {items.length ? (
            <ul className="flex flex-col gap-2" aria-live="polite">
              {items.map((item, i) => (
                <li
                  key={`${item.file.name}-${item.file.size}`}
                  className="rounded-control border-line flex items-center gap-3 border p-3"
                >
                  {item.state === "done" ? (
                    <CheckCircle2 className="text-success size-5 shrink-0" aria-hidden />
                  ) : item.state === "failed" ? (
                    <XCircle className="text-danger size-5 shrink-0" aria-hidden />
                  ) : (
                    <FileText className="text-muted size-5 shrink-0" aria-hidden />
                  )}
                  <div className="flex min-w-0 flex-1 flex-col gap-1">
                    <p className="flex items-center justify-between gap-2 text-sm">
                      <span className="latin truncate" dir="ltr">
                        {item.file.name}
                      </span>
                      <span className="num text-muted shrink-0 text-xs">
                        {t("fileSize", fileSize(item.file.size, locale))}
                      </span>
                    </p>
                    {item.state !== "waiting" ? (
                      <Progress
                        value={Math.round(item.progress * 100)}
                        label={t(`fileState.${item.state}`)}
                      />
                    ) : null}
                  </div>
                  {!running ? (
                    <Button
                      type="button"
                      size="icon-sm"
                      variant="ghost"
                      onClick={() => setItems(items.filter((_, j) => j !== i))}
                      aria-label={t("removeFile", { name: item.file.name })}
                    >
                      <Trash2 aria-hidden />
                    </Button>
                  ) : null}
                </li>
              ))}
            </ul>
          ) : null}
          {items.length ? (
            <p className="num text-muted text-xs">
              {t("totalSize", {
                count: items.length,
                size: t("fileSize", fileSize(total, locale)),
              })}
              {running ? ` · ${Math.round((uploaded / Math.max(total, 1)) * 100)}%` : ""}
            </p>
          ) : null}
        </Card>
        <div className="flex items-center justify-between gap-2">
          <Button
            type="button"
            variant="ghost"
            onClick={() => {
              abort.current?.abort();
              router.push("/imports");
            }}
          >
            <X aria-hidden />
            {tc("cancel")}
          </Button>
          <Button type="submit" variant="primary" size="lg" disabled={!ready || running}>
            <UploadCloud aria-hidden />
            {running ? t("uploading") : t("startUpload")}
          </Button>
        </div>
      </form>
    </div>
  );
}
