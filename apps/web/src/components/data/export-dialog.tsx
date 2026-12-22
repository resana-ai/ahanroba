"use client";

import { Button } from "@resana/ui/button";
import { Dialog, DialogContent, DialogFooter } from "@resana/ui/dialog";
import { Spinner } from "@resana/ui/feedback";
import { Switch } from "@resana/ui/toggles";
import { useQuery } from "@tanstack/react-query";
import { Download, FileCheck2, Play, ShieldCheck, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { getJson, type Schemas, sendJson } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useAction } from "@/lib/use-api";

type Export = Schemas["ExportOut"];

export function ExportDialog({
  open,
  onOpenChange,
  target,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  target: { pool_id?: string; talent_ids?: string[] };
}) {
  const t = useTranslations("exports");
  const tc = useTranslations("common");
  const f = useFormat();
  const [contacts, setContacts] = useState(false);
  const [job, setJob] = useState<Export | null>(null);
  const start = useAction({
    mutationFn: () =>
      sendJson<Export>("POST", "/v1/exports", { ...target, include_contacts: contacts }),
    onSuccess: setJob,
  });
  const poll = useQuery({
    queryKey: ["export", job?.id],
    enabled: Boolean(job?.id),
    queryFn: async () => (await getJson<Export>(`/v1/exports/${job?.id}`)).data,
    refetchInterval: (q) => (q.state.data?.url || q.state.data?.status === "failed" ? false : 1500),
  });
  const current = poll.data ?? job;
  const ready = Boolean(current?.url);
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent title={t("title")} description={t("hint")} closeLabel={tc("close")}>
        {!current ? (
          <div className="flex flex-col gap-4">
            <label className="flex items-center justify-between gap-3 text-sm">
              {t("includeContacts")}
              <Switch checked={contacts} onCheckedChange={setContacts} />
            </label>
            <p className="rounded-control bg-accent-soft text-accent flex items-start gap-2 px-3 py-2 text-xs">
              <ShieldCheck className="mt-0.5 size-4 shrink-0" aria-hidden />
              {t("rules")}
            </p>
          </div>
        ) : (
          <div className="flex flex-col items-center gap-3 py-4 text-center" aria-live="polite">
            {ready ? (
              <FileCheck2 className="text-success size-10" aria-hidden />
            ) : current.status === "failed" ? null : (
              <Spinner label={t("preparing")} />
            )}
            <p className="font-bold">
              {ready ? t("ready") : current.status === "failed" ? t("failed") : t("preparing")}
            </p>
            {ready ? (
              <p className="num text-muted text-sm">{t("rows", { count: current.row_count })}</p>
            ) : null}
            {current.expires_at ? (
              <p className="text-muted text-xs">
                {t("expires", { date: f.date(current.expires_at, true) })}
              </p>
            ) : null}
            <p className="text-muted text-xs break-all">{current.watermark}</p>
          </div>
        )}
        <DialogFooter>
          <Button variant="ghost" onClick={() => onOpenChange(false)}>
            <X aria-hidden />
            {tc("close")}
          </Button>
          {!current ? (
            <Button
              variant="primary"
              onClick={() => start.mutate(undefined)}
              disabled={start.isPending}
            >
              <Play aria-hidden />
              {t("start")}
            </Button>
          ) : ready && current.url ? (
            <Button variant="primary" asChild>
              <a href={current.url} rel="noopener noreferrer">
                <Download aria-hidden />
                {t("download")}
              </a>
            </Button>
          ) : null}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
