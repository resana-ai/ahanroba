"use client";

import { Button } from "@resana/ui/button";
import { Skeleton } from "@resana/ui/feedback";
import { Input, Textarea } from "@resana/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@resana/ui/select";
import { Switch } from "@resana/ui/toggles";
import { Check } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { TimeField } from "@/components/date-field";

import { ReadOnlyNote, Row, Section } from "./parts";
import { type OrgSettings, useOrgSettings } from "./use-settings";

type Draft = Pick<
  OrgSettings,
  | "send_hours_start"
  | "send_hours_end"
  | "skip_fridays"
  | "skip_holidays"
  | "min_step_gap_days"
  | "frequency_cap_days"
  | "not_now_default_months"
  | "open_tracking"
  | "nurture_autonomy"
  | "nurture_daily_cap"
  | "large_campaign_threshold"
  | "sms_daily_cap"
  | "export_daily_records"
  | "kadr_enabled"
  | "kadr_closed_stage"
  | "org_signature"
  | "locale"
>;

function pick(s: OrgSettings): Draft {
  return {
    send_hours_start: s.send_hours_start,
    send_hours_end: s.send_hours_end,
    skip_fridays: s.skip_fridays,
    skip_holidays: s.skip_holidays,
    min_step_gap_days: s.min_step_gap_days,
    frequency_cap_days: s.frequency_cap_days,
    not_now_default_months: s.not_now_default_months,
    open_tracking: s.open_tracking,
    nurture_autonomy: s.nurture_autonomy,
    nurture_daily_cap: s.nurture_daily_cap,
    large_campaign_threshold: s.large_campaign_threshold,
    sms_daily_cap: s.sms_daily_cap,
    export_daily_records: s.export_daily_records,
    kadr_enabled: s.kadr_enabled,
    kadr_closed_stage: s.kadr_closed_stage,
    org_signature: s.org_signature ?? "",
    locale: s.locale,
  };
}

function Editor({
  initial,
  editable,
  onSave,
  saving,
}: {
  initial: Draft;
  editable: boolean;
  onSave: (patch: Partial<Draft>) => void;
  saving: boolean;
}) {
  const t = useTranslations("settings.limits");
  const tc = useTranslations("common");
  const [draft, setDraft] = useState<Draft>(initial);
  const set = <K extends keyof Draft>(key: K, value: Draft[K]) =>
    setDraft((d) => ({ ...d, [key]: value }));
  const changed = (Object.keys(draft) as (keyof Draft)[]).filter((k) => draft[k] !== initial[k]);
  const num = (key: keyof Draft, min: number, max: number) => (
    <Input
      id={`ls-${key}`}
      type="number"
      inputMode="numeric"
      min={min}
      max={max}
      value={Number(draft[key])}
      disabled={!editable}
      onChange={(e) => set(key, Number(e.target.value) as never)}
    />
  );
  return (
    <div className="flex flex-col gap-5">
      <Section title={t("languageTitle")} description={t("languageHint")}>
        <Row label={t("language")} htmlFor="ls-locale">
          <Select
            value={draft.locale}
            onValueChange={(v) => set("locale", v as Draft["locale"])}
            disabled={!editable}
          >
            <SelectTrigger id="ls-locale">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="en">{tc("languages.en")}</SelectItem>
              <SelectItem value="fa">{tc("languages.fa")}</SelectItem>
            </SelectContent>
          </Select>
        </Row>
      </Section>
      <Section title={t("sendingTitle")} description={t("sendingHint")}>
        <Row label={t("sendHours")} hint={t("sendHoursHint")} htmlFor="ls-start">
          <div className="flex items-center gap-2">
            <TimeField
              id="ls-start"
              value={draft.send_hours_start}
              disabled={!editable}
              onChange={(value) => set("send_hours_start", value)}
              label={t("from")}
            />
            <span className="text-muted">–</span>
            <TimeField
              id="ls-end"
              value={draft.send_hours_end}
              disabled={!editable}
              onChange={(value) => set("send_hours_end", value)}
              label={t("to")}
            />
          </div>
        </Row>
        <Row label={t("skipFridays")} htmlFor="ls-fri">
          <Switch
            id="ls-fri"
            checked={draft.skip_fridays}
            disabled={!editable}
            onCheckedChange={(v) => set("skip_fridays", v)}
          />
        </Row>
        <Row label={t("skipHolidays")} hint={t("skipHolidaysHint")} htmlFor="ls-hol">
          <Switch
            id="ls-hol"
            checked={draft.skip_holidays}
            disabled={!editable}
            onCheckedChange={(v) => set("skip_holidays", v)}
          />
        </Row>
        <Row label={t("minGap")} hint={t("minGapHint")} htmlFor="ls-min_step_gap_days">
          {num("min_step_gap_days", 3, 30)}
        </Row>
        <Row label={t("frequency")} hint={t("frequencyHint")} htmlFor="ls-frequency_cap_days">
          {num("frequency_cap_days", 30, 365)}
        </Row>
        <Row label={t("notNow")} hint={t("notNowHint")} htmlFor="ls-notnow">
          <Select
            value={String(draft.not_now_default_months)}
            onValueChange={(v) =>
              set("not_now_default_months", Number(v) as Draft["not_now_default_months"])
            }
            disabled={!editable}
          >
            <SelectTrigger id="ls-notnow">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {[3, 6, 12].map((m) => (
                <SelectItem key={m} value={String(m)}>
                  {t("months", { count: m })}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Row>
        <Row label={t("openTracking")} hint={t("openTrackingHint")} htmlFor="ls-open">
          <Switch
            id="ls-open"
            checked={draft.open_tracking}
            disabled={!editable}
            onCheckedChange={(v) => set("open_tracking", v)}
          />
        </Row>
        <Row label={t("signature")} hint={t("signatureHint")} htmlFor="ls-sig">
          <Textarea
            id="ls-sig"
            rows={3}
            value={draft.org_signature ?? ""}
            disabled={!editable}
            onChange={(e) => set("org_signature", e.target.value)}
            maxLength={500}
          />
        </Row>
      </Section>
      <Section title={t("approvalTitle")} description={t("approvalHint")}>
        <Row
          label={t("largeCampaign")}
          hint={t("largeCampaignHint")}
          htmlFor="ls-large_campaign_threshold"
        >
          {num("large_campaign_threshold", 1, 500)}
        </Row>
        <Row label={t("nurtureAutonomy")} hint={t("nurtureAutonomyHint")} htmlFor="ls-autonomy">
          <Select
            value={draft.nurture_autonomy}
            onValueChange={(v) => set("nurture_autonomy", v as Draft["nurture_autonomy"])}
            disabled={!editable}
          >
            <SelectTrigger id="ls-autonomy">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="human_approval">{t("autonomy.human_approval")}</SelectItem>
              <SelectItem value="autonomous_within_limits">
                {t("autonomy.autonomous_within_limits")}
              </SelectItem>
            </SelectContent>
          </Select>
        </Row>
        <Row label={t("nurtureCap")} htmlFor="ls-nurture_daily_cap">
          {num("nurture_daily_cap", 0, 500)}
        </Row>
      </Section>
      <Section title={t("capsTitle")}>
        <Row label={t("smsCap")} htmlFor="ls-sms_daily_cap">
          {num("sms_daily_cap", 0, 5000)}
        </Row>
        <Row label={t("exportCap")} hint={t("exportCapHint")} htmlFor="ls-export_daily_records">
          {num("export_daily_records", 0, 5000)}
        </Row>
        <Row label={t("kadr")} hint={t("kadrHint")} htmlFor="ls-kadr">
          <Switch
            id="ls-kadr"
            checked={draft.kadr_enabled}
            disabled={!editable}
            onCheckedChange={(v) => set("kadr_enabled", v)}
          />
        </Row>
        {draft.kadr_enabled ? (
          <Row label={t("kadrClosed")} hint={t("kadrClosedHint")} htmlFor="ls-kadr-closed">
            <Select
              value={draft.kadr_closed_stage}
              onValueChange={(v) => set("kadr_closed_stage", v as Draft["kadr_closed_stage"])}
              disabled={!editable}
            >
              <SelectTrigger id="ls-kadr-closed">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {(["keep", "new", "not_now"] as const).map((stage) => (
                  <SelectItem key={stage} value={stage}>
                    {t(`kadrClosedStage.${stage}`)}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </Row>
        ) : null}
      </Section>
      {editable ? (
        <div className="sticky bottom-4 flex justify-end">
          <Button
            variant="primary"
            disabled={!changed.length || saving}
            onClick={() =>
              onSave(
                Object.fromEntries(
                  changed.map((k) => [k, k === "org_signature" ? draft[k] || null : draft[k]]),
                ) as Partial<Draft>,
              )
            }
          >
            <Check aria-hidden />
            {tc("save")}
          </Button>
        </div>
      ) : null}
    </div>
  );
}

export function LimitsSection({ editable }: { editable: boolean }) {
  const { query, settings, save } = useOrgSettings(editable);
  if (!editable) return <ReadOnlyNote />;
  if (query.isLoading || !settings) return <Skeleton className="rounded-card h-96" />;
  return (
    <Editor
      key={query.data?.etag ?? "0"}
      initial={pick(settings)}
      editable={editable}
      saving={save.isPending}
      onSave={(patch) => save.mutate(patch)}
    />
  );
}
