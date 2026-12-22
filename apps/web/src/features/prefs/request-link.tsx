"use client";

import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { RadioCard, RadioGroup } from "@resana/ui/toggles";
import { MailCheck, Send } from "lucide-react";
import { useTranslations } from "next-intl";
import { type FormEvent, useState } from "react";

import { sendJson } from "@/lib/api/client";
import { useAction } from "@/lib/use-api";

import { PublicShell } from "./public-shell";

export function RequestLinkPage() {
  const t = useTranslations("prefs.link");
  const [kind, setKind] = useState<"email" | "phone">("email");
  const [value, setValue] = useState("");
  const [done, setDone] = useState(false);
  const send = useAction({
    mutationFn: () =>
      sendJson(
        "POST",
        "/v1/public/link-requests",
        kind === "email" ? { email: value.trim() } : { phone: value.trim() },
      ),
    onSuccess: () => setDone(true),
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (value.trim().length >= 5) send.mutate(undefined);
  };
  return (
    <PublicShell>
      <Card className="shadow-glow flex flex-col gap-5 p-6 sm:p-8">
        {done ? (
          <div className="flex flex-col items-center gap-3 py-6 text-center" role="status">
            <MailCheck className="text-success size-12" aria-hidden />
            <h1 className="text-xl font-bold">{t("doneTitle")}</h1>
            <p className="text-muted max-w-md text-sm">{t("doneBody")}</p>
          </div>
        ) : (
          <>
            <div className="flex flex-col gap-2">
              <h1 className="text-2xl font-bold tracking-tight text-balance">{t("title")}</h1>
              <p className="text-muted text-sm text-pretty">{t("body")}</p>
            </div>
            <form onSubmit={submit} className="flex flex-col gap-4">
              <RadioGroup
                value={kind}
                onValueChange={(v) => setKind(v as "email" | "phone")}
                className="grid grid-cols-2 gap-2"
                aria-label={t("by")}
              >
                <RadioCard value="email" className="items-center text-center">
                  {t("email")}
                </RadioCard>
                <RadioCard value="phone" className="items-center text-center">
                  {t("phone")}
                </RadioCard>
              </RadioGroup>
              <Field
                label={kind === "email" ? t("email") : t("phone")}
                htmlFor="link-value"
                required
              >
                <Input
                  id="link-value"
                  type={kind === "email" ? "email" : "tel"}
                  dir="ltr"
                  autoComplete={kind === "email" ? "email" : "tel"}
                  value={value}
                  onChange={(e) => setValue(e.target.value)}
                  required
                />
              </Field>
              <Button
                type="submit"
                variant="primary"
                size="lg"
                disabled={value.trim().length < 5 || send.isPending}
              >
                <Send aria-hidden />
                {t("submit")}
              </Button>
            </form>
          </>
        )}
      </Card>
    </PublicShell>
  );
}
