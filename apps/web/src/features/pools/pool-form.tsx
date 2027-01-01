"use client";

import { Button } from "@resana/ui/button";
import { Dialog, DialogContent, DialogFooter } from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { RadioCard, RadioGroup, Switch } from "@resana/ui/toggles";
import { Check, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { type FormEvent, type RefObject, useState } from "react";

import type { Schemas } from "@/lib/api/client";

export type PoolDraft = {
  name: string;
  description: string;
  visibility: "private" | "team";
  shared_with_hiring_managers: boolean;
};

export function PoolForm({
  open,
  onOpenChange,
  returnFocus,
  initial,
  title,
  pending,
  onSubmit,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  returnFocus: RefObject<HTMLButtonElement | null>;
  initial?: Schemas["PoolOut"];
  title: string;
  pending?: boolean;
  onSubmit: (draft: PoolDraft) => void;
}) {
  const t = useTranslations("pools");
  const tc = useTranslations("common");
  const [draft, setDraft] = useState<PoolDraft>({
    name: initial?.name ?? "",
    description: initial?.description ?? "",
    visibility: (initial?.visibility as PoolDraft["visibility"]) ?? "team",
    shared_with_hiring_managers: initial?.shared_with_hiring_managers ?? false,
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (draft.name.trim()) onSubmit({ ...draft, name: draft.name.trim() });
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        title={title}
        closeLabel={tc("close")}
        onCloseAutoFocus={(event) => {
          const button = returnFocus.current;
          if (!button?.isConnected || button.disabled) return;
          event.preventDefault();
          if (document.activeElement === document.body) button.focus();
        }}
      >
        <form onSubmit={submit} className="flex flex-col gap-4">
          <Field label={t("name")} htmlFor="pool-name" required>
            <Input
              id="pool-name"
              value={draft.name}
              placeholder={t("namePlaceholder")}
              onChange={(e) => setDraft({ ...draft, name: e.target.value })}
              required
              maxLength={120}
            />
          </Field>
          <Field label={t("descriptionLabel")} htmlFor="pool-description">
            <Textarea
              id="pool-description"
              rows={3}
              value={draft.description}
              onChange={(e) => setDraft({ ...draft, description: e.target.value })}
            />
          </Field>
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-1.5 text-sm font-medium">{t("visibility")}</legend>
            <RadioGroup
              value={draft.visibility}
              onValueChange={(v) =>
                setDraft({ ...draft, visibility: v as PoolDraft["visibility"] })
              }
              className="grid gap-2 sm:grid-cols-2"
            >
              <RadioCard value="team">
                <span className="font-medium">{t("team")}</span>
                <span className="text-muted text-xs">{t("teamHint")}</span>
              </RadioCard>
              <RadioCard value="private">
                <span className="font-medium">{t("private")}</span>
                <span className="text-muted text-xs">{t("privateHint")}</span>
              </RadioCard>
            </RadioGroup>
          </fieldset>
          <label className="flex items-center justify-between gap-3 text-sm">
            {t("shareHm")}
            <Switch
              checked={draft.shared_with_hiring_managers}
              onCheckedChange={(v) => setDraft({ ...draft, shared_with_hiring_managers: v })}
            />
          </label>
          <DialogFooter>
            <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>
              <X aria-hidden />
              {tc("cancel")}
            </Button>
            <Button type="submit" variant="primary" disabled={pending || !draft.name.trim()}>
              <Check aria-hidden />
              {tc("save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
