"use client";

import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { cn } from "@resana/ui/cn";
import { EmptyState } from "@resana/ui/feedback";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@resana/ui/select";
import { RadioCard, RadioGroup } from "@resana/ui/toggles";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Check, HeartHandshake, Megaphone, RefreshCcw } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { type FormEvent, useState } from "react";

import { PageHeader } from "@/components/page-header";
import { usePools } from "@/components/talent/add-to-pool";
import { Link, useRouter } from "@/i18n/navigation";
import { api, type Schemas, sendJson } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useAction } from "@/lib/use-api";

const GOALS = [
  { value: "outreach", icon: Megaphone },
  { value: "nurture", icon: HeartHandshake },
  { value: "re_permission", icon: RefreshCcw },
] as const;

type Goal = (typeof GOALS)[number]["value"];
const DEFAULT_SENDER = "__default";
const LANGUAGES = ["org", "en", "fa"] as const;
type Language = (typeof LANGUAGES)[number];

export function NewCampaign() {
  const t = useTranslations("campaigns");
  const tc = useTranslations("common");
  const f = useFormat();
  const params = useSearchParams();
  const router = useRouter();
  const pools = usePools();
  const senders = useQuery({
    queryKey: ["senders"],
    queryFn: async () => (await api.GET("/v1/senders")).data ?? [],
  });
  const [step, setStep] = useState(0);
  const [name, setName] = useState("");
  const [goal, setGoal] = useState<Goal>("outreach");
  const [roleTitle, setRoleTitle] = useState("");
  const [poolId, setPoolId] = useState(params.get("pool") ?? "");
  const [senderId, setSenderId] = useState(DEFAULT_SENDER);
  const [language, setLanguage] = useState<Language>("org");
  const create = useAction({
    mutationFn: () =>
      sendJson<Schemas["CampaignOut"]>("POST", "/v1/campaigns", {
        name: name.trim(),
        goal,
        role_title: roleTitle.trim() || null,
        audience: { kind: "pool", pool_id: poolId },
        sender_id: senderId === DEFAULT_SENDER ? null : senderId,
        locale: language === "org" ? null : language,
      }),
    invalidate: [["campaigns"]],
    onSuccess: (c) => router.push(`/campaigns/${c.id}`),
  });
  const steps = [t("wizard.basics"), t("wizard.audience"), t("wizard.sending")];
  const canNext = step === 0 ? name.trim().length > 0 : step === 1 ? Boolean(poolId) : true;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (step < steps.length - 1) {
      if (canNext) setStep(step + 1);
      return;
    }
    create.mutate(undefined);
  };
  const healthy = (senders.data ?? []).filter((s) => s.health !== "suspended");
  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-5">
      <PageHeader title={t("newTitle")} description={t("newDescription")} />
      <ol className="flex items-center gap-2" aria-label={t("wizard.progress")}>
        {steps.map((label, i) => (
          <li key={label} className="flex flex-1 items-center gap-2">
            <span
              aria-current={i === step ? "step" : undefined}
              className={cn(
                "flex size-8 shrink-0 items-center justify-center rounded-full border text-sm font-bold",
                i < step && "bg-success-700 border-transparent text-white",
                i === step && "bg-flow rtl:bg-flow-rtl border-transparent text-white",
                i > step && "border-line text-muted",
              )}
            >
              {i < step ? (
                <Check className="size-4" aria-hidden />
              ) : (
                <span className="num">{f.n(i + 1)}</span>
              )}
            </span>
            <span
              className={cn("hidden text-sm sm:inline", i === step ? "font-bold" : "text-muted")}
            >
              {label}
            </span>
            {i < steps.length - 1 ? <span aria-hidden className="bg-line h-px flex-1" /> : null}
          </li>
        ))}
      </ol>
      <Card className="p-5 sm:p-6">
        <form onSubmit={submit} className="flex flex-col gap-5">
          {step === 0 ? (
            <>
              <Field label={t("name")} htmlFor="c-name" required>
                <Input
                  id="c-name"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder={t("namePlaceholder")}
                  maxLength={200}
                  autoFocus
                  required
                />
              </Field>
              <fieldset>
                <legend className="mb-1.5 text-sm font-medium">{t("goalLabel")}</legend>
                <RadioGroup
                  value={goal}
                  onValueChange={(v) => setGoal(v as Goal)}
                  className="grid gap-2 sm:grid-cols-3"
                >
                  {GOALS.map(({ value, icon: Icon }) => (
                    <RadioCard key={value} value={value}>
                      <Icon className="text-accent size-5" aria-hidden />
                      <span className="font-medium">{t(`goal.${value}`)}</span>
                      <span className="text-muted text-xs">{t(`goalHint.${value}`)}</span>
                    </RadioCard>
                  ))}
                </RadioGroup>
              </fieldset>
              <Field label={t("roleTitle")} htmlFor="c-role" hint={t("roleTitleHint")}>
                <Input
                  id="c-role"
                  value={roleTitle}
                  onChange={(e) => setRoleTitle(e.target.value)}
                  maxLength={200}
                />
              </Field>
            </>
          ) : null}
          {step === 1 ? (
            pools.data?.length === 0 ? (
              <EmptyState
                art="plane"
                title={t("noPools")}
                description={t("noPoolsBody")}
                action={
                  <Link href="/search" className="text-accent text-sm hover:underline">
                    {t("goSearch")}
                  </Link>
                }
              />
            ) : (
              <fieldset>
                <legend className="mb-1.5 text-sm font-medium">{t("audiencePool")}</legend>
                <p className="text-muted mb-3 text-xs">{t("audienceHint")}</p>
                <RadioGroup
                  value={poolId}
                  onValueChange={setPoolId}
                  className="grid max-h-96 gap-2 overflow-y-auto p-1 sm:grid-cols-2"
                >
                  {pools.data?.map((p) => (
                    <RadioCard key={p.id} value={p.id}>
                      <span className="flex w-full items-center justify-between gap-2">
                        <span className="font-medium">{p.name}</span>
                        <span className="num text-muted text-xs">
                          {t("audienceCount", { count: p.member_count })}
                        </span>
                      </span>
                      {p.description ? (
                        <span className="text-muted line-clamp-1 text-xs">{p.description}</span>
                      ) : null}
                    </RadioCard>
                  ))}
                </RadioGroup>
              </fieldset>
            )
          ) : null}
          {step === 2 ? (
            <>
              <Field label={t("sender")} htmlFor="c-sender" hint={t("senderHint")}>
                <Select value={senderId} onValueChange={setSenderId}>
                  <SelectTrigger id="c-sender">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value={DEFAULT_SENDER}>{t("defaultSender")}</SelectItem>
                    {healthy.map((s) => (
                      <SelectItem key={s.id} value={s.id}>
                        {s.name}
                        {s.address ? ` · ${s.address}` : ""}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </Field>
              <fieldset>
                <legend className="mb-1.5 text-sm font-medium">{t("messageLanguage")}</legend>
                <RadioGroup
                  value={language}
                  onValueChange={(v) => setLanguage(v as Language)}
                  className="grid gap-2 sm:grid-cols-3"
                >
                  {LANGUAGES.map((value) => (
                    <RadioCard key={value} value={value} className="items-center text-center">
                      {tc(`languages.${value}`)}
                    </RadioCard>
                  ))}
                </RadioGroup>
              </fieldset>
              <p className="rounded-control bg-accent-soft text-accent px-3 py-2 text-xs">
                {t("nextHint")}
              </p>
            </>
          ) : null}
          <div className="border-line flex items-center justify-between gap-2 border-t pt-4">
            <Button
              type="button"
              variant="ghost"
              onClick={() => (step ? setStep(step - 1) : router.push("/campaigns"))}
            >
              {step ? tc("previous") : tc("cancel")}
            </Button>
            <Button type="submit" variant="primary" disabled={!canNext || create.isPending}>
              {step < steps.length - 1 ? tc("next") : t("createDraft")}
              <ArrowLeft className="ltr:rotate-180" aria-hidden />
            </Button>
          </div>
        </form>
      </Card>
    </div>
  );
}
