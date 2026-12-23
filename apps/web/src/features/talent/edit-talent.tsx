"use client";

import { Button } from "@resana/ui/button";
import { Dialog, DialogContent, DialogFooter } from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { Switch } from "@resana/ui/toggles";
import { Check, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { type FormEvent, useState } from "react";

import { ChipInput } from "@/components/data/chips";
import { type Schemas, sendJson } from "@/lib/api/client";
import { useAction } from "@/lib/use-api";

type Talent = Schemas["TalentOut"];

export function EditTalentDialog({
  talent,
  etag,
  open,
  onOpenChange,
}: {
  talent: Talent;
  etag: string | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const t = useTranslations("talent");
  const tc = useTranslations("common");
  const [draft, setDraft] = useState({
    name_fa: talent.name_fa ?? "",
    name_en: talent.name_en ?? "",
    headline: talent.headline ?? "",
    city: talent.city ?? "",
    experience_years: talent.experience_years != null ? String(talent.experience_years) : "",
    remote_ok: Boolean(talent.remote_ok),
    skills: talent.skills,
    summary: talent.summary ?? "",
  });
  const save = useAction({
    mutationFn: () =>
      sendJson<Talent>(
        "PATCH",
        `/v1/talent/${talent.id}`,
        {
          name_fa: draft.name_fa.trim() || null,
          name_en: draft.name_en.trim() || null,
          headline: draft.headline.trim() || null,
          city: draft.city.trim() || null,
          experience_years: draft.experience_years.trim() ? Number(draft.experience_years) : null,
          remote_ok: draft.remote_ok,
          skills: draft.skills,
          summary: draft.summary.trim() || null,
        },
        etag ? { "If-Match": etag } : undefined,
      ),
    invalidate: [["talent"]],
    success: tc("saved"),
    onSuccess: () => onOpenChange(false),
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    save.mutate(undefined);
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent title={t("editProfile")} side="end" closeLabel={tc("close")}>
        <form onSubmit={submit} className="flex flex-col gap-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label={t("nameFa")} htmlFor="et-name-fa">
              <Input
                id="et-name-fa"
                value={draft.name_fa}
                onChange={(e) => setDraft({ ...draft, name_fa: e.target.value })}
                maxLength={200}
              />
            </Field>
            <Field label={t("nameEn")} htmlFor="et-name-en">
              <Input
                id="et-name-en"
                dir="ltr"
                value={draft.name_en}
                onChange={(e) => setDraft({ ...draft, name_en: e.target.value })}
                maxLength={200}
              />
            </Field>
          </div>
          <Field label={t("headline")} htmlFor="et-headline">
            <Input
              id="et-headline"
              value={draft.headline}
              onChange={(e) => setDraft({ ...draft, headline: e.target.value })}
              maxLength={300}
            />
          </Field>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label={t("city")} htmlFor="et-city">
              <Input
                id="et-city"
                value={draft.city}
                onChange={(e) => setDraft({ ...draft, city: e.target.value })}
                maxLength={100}
              />
            </Field>
            <Field label={t("experienceYears")} htmlFor="et-years">
              <Input
                id="et-years"
                type="number"
                min={0}
                max={60}
                inputMode="numeric"
                value={draft.experience_years}
                onChange={(e) => setDraft({ ...draft, experience_years: e.target.value })}
              />
            </Field>
          </div>
          <label className="flex items-center justify-between gap-3 text-sm">
            {t("remote")}
            <Switch
              checked={draft.remote_ok}
              onCheckedChange={(v) => setDraft({ ...draft, remote_ok: v })}
            />
          </label>
          <Field label={t("skills")} htmlFor="et-skills" hint={t("skillsHint")}>
            <ChipInput
              id="et-skills"
              value={draft.skills}
              onChange={(v) => setDraft({ ...draft, skills: v })}
            />
          </Field>
          <Field label={t("summary")} htmlFor="et-summary">
            <Textarea
              id="et-summary"
              rows={5}
              value={draft.summary}
              onChange={(e) => setDraft({ ...draft, summary: e.target.value })}
              maxLength={4000}
            />
          </Field>
          <DialogFooter>
            <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>
              <X aria-hidden />
              {tc("cancel")}
            </Button>
            <Button type="submit" variant="primary" disabled={save.isPending}>
              <Check aria-hidden />
              {tc("save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
