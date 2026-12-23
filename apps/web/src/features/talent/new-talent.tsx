"use client";

import { Button } from "@resana/ui/button";
import { Dialog, DialogContent, DialogFooter } from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@resana/ui/select";
import { Switch } from "@resana/ui/toggles";
import { Check, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { type FormEvent, useState } from "react";

import { DateField } from "@/components/date-field";
import { ChipInput } from "@/components/data/chips";
import { useRouter } from "@/i18n/navigation";
import { type Schemas, sendJson } from "@/lib/api/client";
import { useAction } from "@/lib/use-api";

const BASES = [
  "candidate_submitted",
  "applied_to_org",
  "referral_with_consent",
  "explicit_consent",
] as const;
const SOURCES = ["manual", "referral", "cv_upload"] as const;

type Draft = {
  name_fa: string;
  name_en: string;
  headline: string;
  city: string;
  experience_years: string;
  remote_ok: boolean;
  skills: string[];
  email: string;
  phone: string;
  source_type: (typeof SOURCES)[number];
  lawful_basis: (typeof BASES)[number];
  evidence_ref: string;
  collected_at: string;
  notice_given: boolean;
  description: string;
};

const EMPTY: Draft = {
  name_fa: "",
  name_en: "",
  headline: "",
  city: "",
  experience_years: "",
  remote_ok: false,
  skills: [],
  email: "",
  phone: "",
  source_type: "manual",
  lawful_basis: "candidate_submitted",
  evidence_ref: "",
  collected_at: "",
  notice_given: false,
  description: "",
};

export function NewTalentDialog({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const t = useTranslations("talent");
  const tb = useTranslations("basis");
  const tsrc = useTranslations("source");
  const tc = useTranslations("common");
  const router = useRouter();
  const [draft, setDraft] = useState<Draft>(EMPTY);
  const set = <K extends keyof Draft>(key: K, value: Draft[K]) =>
    setDraft((d) => ({ ...d, [key]: value }));
  const create = useAction({
    mutationFn: () => {
      const contacts = [
        ...(draft.email.trim() ? [{ type: "email" as const, value: draft.email.trim() }] : []),
        ...(draft.phone.trim() ? [{ type: "phone" as const, value: draft.phone.trim() }] : []),
      ];
      const years = draft.experience_years.trim() ? Number(draft.experience_years) : null;
      return sendJson<Schemas["TalentOut"]>("POST", "/v1/talent", {
        name_fa: draft.name_fa.trim() || null,
        name_en: draft.name_en.trim() || null,
        headline: draft.headline.trim() || null,
        city: draft.city.trim() || null,
        experience_years: years,
        remote_ok: draft.remote_ok,
        skills: draft.skills,
        contacts,
        provenance: {
          source_type: draft.source_type,
          lawful_basis: draft.lawful_basis,
          evidence_ref: draft.evidence_ref.trim(),
          collected_at: draft.collected_at ? new Date(draft.collected_at).toISOString() : null,
          notice_given: draft.notice_given,
          description: draft.description.trim() || null,
        },
      });
    },
    invalidate: [["talent"]],
    onSuccess: (out) => {
      onOpenChange(false);
      setDraft(EMPTY);
      router.push(`/talent/${out.id}`);
    },
  });
  const ready = Boolean(
    (draft.name_fa.trim() || draft.name_en.trim()) && draft.evidence_ref.trim().length >= 3,
  );
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (ready) create.mutate(undefined);
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        title={t("createTitle")}
        description={t("createHint")}
        side="end"
        closeLabel={tc("close")}
      >
        <form onSubmit={submit} className="flex flex-col gap-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label={t("nameFa")} htmlFor="nt-name-fa">
              <Input
                id="nt-name-fa"
                value={draft.name_fa}
                onChange={(e) => set("name_fa", e.target.value)}
                maxLength={200}
                autoFocus
              />
            </Field>
            <Field label={t("nameEn")} htmlFor="nt-name-en">
              <Input
                id="nt-name-en"
                dir="ltr"
                value={draft.name_en}
                onChange={(e) => set("name_en", e.target.value)}
                maxLength={200}
              />
            </Field>
          </div>
          <Field label={t("headline")} htmlFor="nt-headline">
            <Input
              id="nt-headline"
              value={draft.headline}
              onChange={(e) => set("headline", e.target.value)}
              maxLength={300}
            />
          </Field>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label={t("city")} htmlFor="nt-city">
              <Input
                id="nt-city"
                value={draft.city}
                onChange={(e) => set("city", e.target.value)}
                maxLength={100}
              />
            </Field>
            <Field label={t("experienceYears")} htmlFor="nt-years">
              <Input
                id="nt-years"
                type="number"
                inputMode="numeric"
                min={0}
                max={60}
                value={draft.experience_years}
                onChange={(e) => set("experience_years", e.target.value)}
              />
            </Field>
          </div>
          <label className="flex items-center justify-between gap-3 text-sm">
            {t("remote")}
            <Switch checked={draft.remote_ok} onCheckedChange={(v) => set("remote_ok", v)} />
          </label>
          <Field label={t("skills")} htmlFor="nt-skills" hint={t("skillsHint")}>
            <ChipInput id="nt-skills" value={draft.skills} onChange={(v) => set("skills", v)} />
          </Field>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label={t("email")} htmlFor="nt-email">
              <Input
                id="nt-email"
                type="email"
                dir="ltr"
                value={draft.email}
                onChange={(e) => set("email", e.target.value)}
                autoComplete="off"
              />
            </Field>
            <Field label={t("phone")} htmlFor="nt-phone">
              <Input
                id="nt-phone"
                type="tel"
                dir="ltr"
                value={draft.phone}
                onChange={(e) => set("phone", e.target.value)}
                autoComplete="off"
              />
            </Field>
          </div>
          <fieldset className="rounded-control border-line bg-surface-2/50 flex flex-col gap-3 border p-3">
            <legend className="px-1 text-sm font-bold">{t("provenance")}</legend>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label={t("sourceLabel")} htmlFor="nt-source">
                <Select
                  value={draft.source_type}
                  onValueChange={(v) => set("source_type", v as Draft["source_type"])}
                >
                  <SelectTrigger id="nt-source">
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
              <Field label={t("basisLabel")} htmlFor="nt-basis" required>
                <Select
                  value={draft.lawful_basis}
                  onValueChange={(v) => set("lawful_basis", v as Draft["lawful_basis"])}
                >
                  <SelectTrigger id="nt-basis">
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
            <Field label={t("evidenceRef")} htmlFor="nt-evidence" hint={t("evidenceHint")} required>
              <Input
                id="nt-evidence"
                value={draft.evidence_ref}
                onChange={(e) => set("evidence_ref", e.target.value)}
                minLength={3}
                maxLength={300}
                required
              />
            </Field>
            <Field label={t("collected")} htmlFor="nt-collected">
              <DateField
                id="nt-collected"
                value={draft.collected_at}
                onChange={(value) => set("collected_at", value)}
                max={new Date().toISOString().slice(0, 10)}
              />
            </Field>
            <Field label={t("provenanceNote")} htmlFor="nt-desc">
              <Textarea
                id="nt-desc"
                rows={2}
                value={draft.description}
                onChange={(e) => set("description", e.target.value)}
                maxLength={500}
              />
            </Field>
            <label className="flex items-center justify-between gap-3 text-sm">
              {t("notice")}
              <Switch
                checked={draft.notice_given}
                onCheckedChange={(v) => set("notice_given", v)}
              />
            </label>
          </fieldset>
          <DialogFooter>
            <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>
              <X aria-hidden />
              {tc("cancel")}
            </Button>
            <Button type="submit" variant="primary" disabled={!ready || create.isPending}>
              <Check aria-hidden />
              {tc("save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
