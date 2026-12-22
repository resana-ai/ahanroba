"use client";

import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@resana/ui/select";
import { Braces, Check, Lock, Plus, Trash2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { useRef, useState } from "react";

import { Refine } from "@/components/refine";
import { type Schemas, sendJson } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useAction } from "@/lib/use-api";

type Campaign = Schemas["CampaignOut"];
type Draft = {
  channel: "email" | "sms";
  delay_days: number;
  subject: string;
  body: string;
  personalization: boolean;
};

const VARIABLES = [
  "first_name",
  "personal_line",
  "role_title",
  "org_name",
  "sender_name",
  "signature",
  "provenance",
  "unsubscribe_url",
  "preference_url",
  "interested_url",
  "not_now_url",
] as const;

function fromCampaign(c: Campaign): Draft[] {
  return c.steps.map((s) => ({
    channel: s.channel === "sms" ? "sms" : "email",
    delay_days: s.delay_days,
    subject: s.subject ?? "",
    body: s.body,
    personalization: s.personalization,
  }));
}

function StepCard({
  step,
  index,
  editable,
  onChange,
  onRemove,
}: {
  step: Draft;
  index: number;
  editable: boolean;
  onChange: (next: Draft) => void;
  onRemove?: () => void;
}) {
  const t = useTranslations("campaigns.steps");
  const tcon = useTranslations("contact.channel");
  const f = useFormat();
  const body = useRef<HTMLTextAreaElement>(null);
  const insert = (name: string) => {
    const el = body.current;
    const token = `{{${name}}}`;
    if (!el) {
      onChange({ ...step, body: `${step.body}${token}` });
      return;
    }
    const start = el.selectionStart ?? step.body.length;
    const end = el.selectionEnd ?? step.body.length;
    const next = `${step.body.slice(0, start)}${token}${step.body.slice(end)}`;
    onChange({ ...step, body: next });
    requestAnimationFrame(() => {
      el.focus();
      el.setSelectionRange(start + token.length, start + token.length);
    });
  };
  return (
    <Card className="flex flex-col gap-4 p-5">
      <div className="flex items-center justify-between gap-2">
        <h3 className="flex items-center gap-2 font-bold">
          <span className="num bg-flow rtl:bg-flow-rtl flex size-7 items-center justify-center rounded-full text-sm text-white">
            {f.n(index + 1)}
          </span>
          {index === 0 ? t("first") : t("followUp", { n: index })}
        </h3>
        {onRemove ? (
          <Button
            size="icon-sm"
            variant="ghost"
            onClick={onRemove}
            aria-label={t("remove", { n: index + 1 })}
          >
            <Trash2 aria-hidden />
          </Button>
        ) : null}
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label={t("channel")} htmlFor={`st-ch-${index}`}>
          <Select
            value={step.channel}
            onValueChange={(v) => onChange({ ...step, channel: v as Draft["channel"] })}
            disabled={!editable}
          >
            <SelectTrigger id={`st-ch-${index}`}>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="email">{tcon("email")}</SelectItem>
              <SelectItem value="sms">{tcon("sms")}</SelectItem>
            </SelectContent>
          </Select>
        </Field>
        <Field
          label={index === 0 ? t("startDelay") : t("delay")}
          htmlFor={`st-delay-${index}`}
          hint={index === 0 ? undefined : t("delayHint")}
        >
          <Input
            id={`st-delay-${index}`}
            type="number"
            inputMode="numeric"
            min={index === 0 ? 0 : 3}
            max={60}
            value={step.delay_days}
            disabled={!editable}
            onChange={(e) => onChange({ ...step, delay_days: Number(e.target.value) || 0 })}
          />
        </Field>
      </div>
      {step.channel === "email" ? (
        <Field label={t("subject")} htmlFor={`st-subj-${index}`}>
          <Input
            id={`st-subj-${index}`}
            value={step.subject}
            disabled={!editable}
            maxLength={300}
            onChange={(e) => onChange({ ...step, subject: e.target.value })}
          />
        </Field>
      ) : null}
      <Field
        label={t("body")}
        htmlFor={`st-body-${index}`}
        hint={step.channel === "sms" ? t("smsHint", { count: step.body.length }) : undefined}
      >
        <Textarea
          ref={body}
          id={`st-body-${index}`}
          rows={9}
          value={step.body}
          disabled={!editable}
          maxLength={5000}
          onChange={(e) => onChange({ ...step, body: e.target.value })}
          dir="auto"
        />
      </Field>
      {editable ? (
        <Refine
          maxLength={5000}
          surface="campaign_step"
          field="Outreach message to a person in a talent pool"
          facts={{ channel: step.channel, step: index + 1 }}
          actions={["clearer", "shorten", "friendly", "formal", "fix"]}
          value={step.body}
          onChange={(text) => onChange({ ...step, body: text })}
        />
      ) : null}
      {editable ? (
        <div className="flex flex-col gap-1.5">
          <p className="text-muted flex items-center gap-1 text-xs font-medium">
            <Braces className="size-3.5" aria-hidden />
            {t("variables")}
          </p>
          <div className="flex flex-wrap gap-1.5">
            {VARIABLES.map((v) => (
              <button
                key={v}
                type="button"
                onClick={() => insert(v)}
                className="border-line bg-surface-2 hover:border-accent hover:text-accent rounded-full border px-2.5 py-1 text-xs"
              >
                {t(`var.${v}`)}
              </button>
            ))}
          </div>
        </div>
      ) : null}
    </Card>
  );
}

export function StepsEditor({ campaign, editable }: { campaign: Campaign; editable: boolean }) {
  const t = useTranslations("campaigns.steps");
  const tc = useTranslations("common");
  const [steps, setSteps] = useState<Draft[]>(() => fromCampaign(campaign));
  const dirty = JSON.stringify(steps) !== JSON.stringify(fromCampaign(campaign));
  const save = useAction({
    mutationFn: () =>
      sendJson<Campaign>("PUT", `/v1/campaigns/${campaign.id}/steps`, {
        steps: steps.map((s) => ({
          channel: s.channel,
          delay_days: s.delay_days,
          subject: s.channel === "email" ? s.subject || null : null,
          body: s.body,
          personalization: s.personalization,
        })),
      }),
    invalidate: [["campaign", campaign.id]],
    success: tc("saved"),
  });
  const add = () => {
    const last = steps[steps.length - 1];
    setSteps([
      ...steps,
      {
        channel: last?.channel ?? "email",
        delay_days: 3,
        subject: last?.subject ?? "",
        body: "",
        personalization: true,
      },
    ]);
  };
  return (
    <div className="flex flex-col gap-4">
      {!editable ? (
        <p className="rounded-control bg-surface-2 text-muted flex items-center gap-2 px-3 py-2 text-xs">
          <Lock className="size-3.5" aria-hidden />
          {t("locked")}
        </p>
      ) : null}
      {steps.map((s, i) => (
        <StepCard
          key={i}
          step={s}
          index={i}
          editable={editable}
          onChange={(next) => setSteps(steps.map((x, j) => (j === i ? next : x)))}
          onRemove={editable && i > 0 ? () => setSteps(steps.filter((_, j) => j !== i)) : undefined}
        />
      ))}
      {editable ? (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Button variant="outline" onClick={add} disabled={steps.length >= 3}>
            <Plus aria-hidden />
            {steps.length >= 3 ? t("maxSteps") : t("add")}
          </Button>
          <Button
            variant="primary"
            onClick={() => save.mutate(undefined)}
            disabled={!dirty || save.isPending || steps.some((s) => !s.body.trim())}
          >
            <Check aria-hidden />
            {t("save")}
          </Button>
        </div>
      ) : null}
    </div>
  );
}
