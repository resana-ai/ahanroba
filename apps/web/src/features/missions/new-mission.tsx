"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { Checkbox } from "@resana/ui/toggles";
import { Bot, ShieldAlert, Sparkles, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { type FormEvent, useState } from "react";

import { ChipInput } from "@/components/data/chips";
import { PageHeader } from "@/components/page-header";
import { useRouter } from "@/i18n/navigation";
import { ApiError, type Schemas, sendJson } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useAction } from "@/lib/use-api";

function count(value: string) {
  const digits = value.replace(/[۰-۹٠-٩]/g, (digit) => String(digit.charCodeAt(0) % 16));
  return /^[0-9]+$/.test(digits) ? Number(digits) : NaN;
}

export function NewMission() {
  const t = useTranslations("missions");
  const tc = useTranslations("common");
  const tsens = useTranslations("sensitive");
  const f = useFormat();
  const router = useRouter();
  const [title, setTitle] = useState("");
  const [brief, setBrief] = useState("");
  const [must, setMust] = useState<string[]>([]);
  const [nice, setNice] = useState<string[]>([]);
  const [offLimits, setOffLimits] = useState<string[]>([]);
  const [targetText, setTargetText] = useState("25");
  const [own, setOwn] = useState(true);
  const [network, setNetwork] = useState(true);
  const [budgetText, setBudgetText] = useState("200");
  const target = count(targetText);
  const maxAssessed = count(budgetText);
  const targetValid = target >= 10 && target <= 100;
  const budgetValid = maxAssessed >= 10 && maxAssessed <= 2000;
  const [rejected, setRejected] = useState<string[] | null>(null);
  const create = useAction({
    mutationFn: () =>
      sendJson<Schemas["MissionOut"]>("POST", "/v1/missions", {
        title: title.trim() || null,
        brief: brief.trim(),
        must_have: must,
        nice_to_have: nice,
        target_count: target,
        sources: [...(own ? ["own"] : []), ...(network ? ["network"] : [])],
        off_limits: offLimits,
        budget: { max_assessed: maxAssessed },
      }),
    onMutate: () => setRejected(null),
    invalidate: [["missions"]],
    onSuccess: (m) => router.push(`/missions/${m.id}`),
    onError: (error) => {
      if (error instanceof ApiError && error.slug === "sensitive-filter-rejected") {
        const list = error.problem.rejected;
        setRejected(Array.isArray(list) ? list.map(String) : []);
      }
    },
  });
  const valid = brief.trim().length >= 10 && (own || network) && targetValid && budgetValid;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (valid && !create.isPending) create.mutate(undefined);
  };
  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-5">
      <PageHeader
        eyebrow={t("agentEyebrow")}
        title={t("newTitle")}
        description={t("newDescription")}
      />
      <form onSubmit={submit} className="flex flex-col gap-5">
        <Card className="flex flex-col gap-4 p-5 sm:p-6">
          <Field label={t("titleLabel")} htmlFor="m-title">
            <Input
              id="m-title"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder={t("titlePlaceholder")}
              maxLength={200}
            />
          </Field>
          <Field label={t("brief")} htmlFor="m-brief" hint={t("briefHint")} required>
            <Textarea
              id="m-brief"
              rows={6}
              value={brief}
              onChange={(e) => setBrief(e.target.value)}
              placeholder={t("briefPlaceholder")}
              maxLength={4000}
              required
            />
          </Field>
          {rejected ? (
            <div
              role="alert"
              className="rounded-control border-red-copper/30 bg-red-copper/10 flex items-start gap-3 border p-3 text-sm"
            >
              <ShieldAlert className="text-danger mt-0.5 size-5 shrink-0" aria-hidden />
              <div className="flex flex-col gap-1">
                <p className="font-bold">{t("rejectedTitle")}</p>
                <p className="text-muted">{t("rejectedBody")}</p>
                {rejected.length ? (
                  <p className="flex flex-wrap gap-1">
                    {rejected.map((r) => (
                      <Badge key={r} tone="danger">
                        {tsens.has(r) ? tsens(r) : r}
                      </Badge>
                    ))}
                  </p>
                ) : null}
              </div>
            </div>
          ) : null}
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={t("mustHave")} htmlFor="m-must" hint={t("chipsHint")}>
              <ChipInput id="m-must" value={must} onChange={setMust} tone="violet" />
            </Field>
            <Field label={t("niceToHave")} htmlFor="m-nice" hint={t("chipsHint")}>
              <ChipInput id="m-nice" value={nice} onChange={setNice} />
            </Field>
          </div>
          <Field label={t("offLimits")} htmlFor="m-off" hint={t("offLimitsHint")}>
            <ChipInput id="m-off" value={offLimits} onChange={setOffLimits} tone="copper" />
          </Field>
        </Card>
        <Card className="flex flex-col gap-4 p-5 sm:p-6">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field
              label={t("targetCount")}
              htmlFor="m-target"
              hint={t("targetHint")}
              error={!targetValid && t("targetHint")}
            >
              <Input
                id="m-target"
                inputMode="numeric"
                required
                aria-invalid={!targetValid}
                aria-describedby="m-target-hint"
                value={targetText}
                onChange={(e) => setTargetText(e.target.value)}
              />
            </Field>
            <Field
              label={t("maxAssessed")}
              htmlFor="m-budget"
              hint={t("maxAssessedHint")}
              error={!budgetValid && <bdi dir="ltr">{f.digits("10–2000")}</bdi>}
            >
              <Input
                id="m-budget"
                inputMode="numeric"
                required
                aria-invalid={!budgetValid}
                aria-describedby="m-budget-hint"
                value={budgetText}
                onChange={(e) => setBudgetText(e.target.value)}
              />
            </Field>
          </div>
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-1 text-sm font-medium">{t("sourcesLabel")}</legend>
            <label className="flex items-center gap-2 text-sm">
              <Checkbox checked={own} onCheckedChange={(v) => setOwn(v === true)} />
              {t("sources.own")}
            </label>
            <label className="flex items-center gap-2 text-sm">
              <Checkbox checked={network} onCheckedChange={(v) => setNetwork(v === true)} />
              {t("sources.network")}
              <span className="text-muted text-xs">{t("networkQuotaNote")}</span>
            </label>
          </fieldset>
          <p className="rounded-control bg-accent-soft text-accent flex items-start gap-2 px-3 py-2 text-xs">
            <Bot className="mt-0.5 size-4 shrink-0" aria-hidden />
            {t("agentRules")}
          </p>
        </Card>
        <div className="flex items-center justify-between gap-2">
          <Button type="button" variant="ghost" onClick={() => router.push("/missions")}>
            <X aria-hidden />
            {tc("cancel")}
          </Button>
          <Button type="submit" variant="primary" size="lg" disabled={!valid || create.isPending}>
            <Sparkles aria-hidden />
            {t("start")}
          </Button>
        </div>
        {budgetValid && (
          <p className="num text-muted text-center text-xs">
            {t("budgetNote", { count: maxAssessed, formatted: f.n(maxAssessed) })}
          </p>
        )}
      </form>
    </div>
  );
}
