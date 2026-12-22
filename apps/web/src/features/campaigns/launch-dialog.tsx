"use client";

import { Button } from "@resana/ui/button";
import { Dialog, DialogContent, DialogFooter } from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { Textarea } from "@resana/ui/input";
import { Check, ShieldCheck, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { type Schemas, sendJson } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useAction } from "@/lib/use-api";

type Preview = Schemas["PreviewOut"];

export function LaunchDialog({
  campaignId,
  preview,
  open,
  onOpenChange,
}: {
  campaignId: string;
  preview: Preview | undefined;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const t = useTranslations("campaigns.launch");
  const tc = useTranslations("common");
  const f = useFormat();
  const [note, setNote] = useState("");
  const launch = useAction({
    mutationFn: () =>
      sendJson<Schemas["LaunchOut"]>("POST", `/v1/campaigns/${campaignId}/launch`, {
        note_for_approver: note.trim() || null,
      }),
    invalidate: [["campaign", campaignId], ["campaigns"], ["approvals"]],
    success: t("sent"),
    onSuccess: () => onOpenChange(false),
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent title={t("title")} description={t("description")} closeLabel={tc("close")}>
        <div className="flex flex-col gap-4">
          {preview ? (
            <dl className="rounded-control border-line bg-surface-2/50 grid grid-cols-2 gap-3 border p-3 text-sm">
              <dt className="text-muted">{t("included")}</dt>
              <dd className="num text-end font-bold">{f.n(preview.audience.included)}</dd>
              <dt className="text-muted">{t("excluded")}</dt>
              <dd className="num text-end font-bold">{f.n(preview.audience.excluded)}</dd>
            </dl>
          ) : null}
          <Field label={t("note")} htmlFor="launch-note" hint={t("noteHint")}>
            <Textarea
              id="launch-note"
              rows={3}
              value={note}
              onChange={(e) => setNote(e.target.value)}
              maxLength={200}
            />
          </Field>
          <p className="rounded-control bg-accent-soft text-accent flex items-start gap-2 px-3 py-2 text-xs">
            <ShieldCheck className="mt-0.5 size-4 shrink-0" aria-hidden />
            {t("rules")}
          </p>
        </div>
        <DialogFooter>
          <Button variant="ghost" onClick={() => onOpenChange(false)}>
            <X aria-hidden />
            {tc("cancel")}
          </Button>
          <Button
            variant="primary"
            onClick={() => launch.mutate(undefined)}
            disabled={launch.isPending}
          >
            <Check aria-hidden />
            {t("submit")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
