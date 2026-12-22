"use client";

import { Badge } from "@resana/ui/badge";
import { Button, buttonVariants } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { Skeleton } from "@resana/ui/feedback";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { toast } from "@resana/ui/toast";
import { Switch } from "@resana/ui/toggles";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BellOff,
  CalendarClock,
  Check,
  Clock,
  Download,
  FileQuestion,
  Heart,
  Info,
  LinkIcon,
  Mail,
  MessageSquare,
  Trash2,
  Undo2,
  UserPen,
  X,
} from "lucide-react";
import { useTranslations } from "next-intl";
import { type FormEvent, type ReactNode, useState } from "react";

import { Link } from "@/i18n/navigation";
import { ApiError, getJson, type Schemas, sendJson } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useAction } from "@/lib/use-api";

import { PublicShell } from "./public-shell";

type Page = Schemas["PreferencePageOut"];
type Action = Schemas["PreferenceUpdateIn"];

function Block({ icon, title, children }: { icon: ReactNode; title: string; children: ReactNode }) {
  return (
    <Card className="flex flex-col gap-4 p-5 sm:p-6">
      <h2 className="flex items-center gap-2 text-base font-bold">
        {icon}
        {title}
      </h2>
      {children}
    </Card>
  );
}

function DataRequest({ token }: { token: string }) {
  const t = useTranslations("prefs.data");
  const f = useFormat();
  const [kind, setKind] = useState<"export" | "delete" | null>(null);
  const [otp, setOtp] = useState<Schemas["OtpRequestOut"] | null>(null);
  const [code, setCode] = useState("");
  const [done, setDone] = useState<Schemas["DataRequestOut"] | null>(null);
  const request = useAction({
    mutationFn: (k: "export" | "delete") =>
      sendJson<Schemas["OtpRequestOut"]>("POST", `/v1/public/preferences/${token}/otp`, {
        kind: k,
      }),
    onSuccess: (out, k) => {
      setKind(k);
      setOtp(out);
    },
  });
  const verify = useAction({
    mutationFn: () =>
      sendJson<Schemas["DataRequestOut"]>("POST", `/v1/public/preferences/${token}/data-request`, {
        otp_id: otp?.otp_id,
        code: code.trim(),
        kind,
      }),
    onSuccess: setDone,
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (code.trim().length >= 4) verify.mutate(undefined);
  };
  if (done) {
    return (
      <p
        role="status"
        className="rounded-control bg-success/10 text-success-700 dark:text-success-300 px-3 py-3 text-sm"
      >
        {t(done.kind === "delete" ? "deleteRecorded" : "exportRecorded", {
          date: f.date(done.due_at, true),
        })}
      </p>
    );
  }
  if (otp && kind) {
    return (
      <form onSubmit={submit} className="flex flex-col gap-3">
        <p className="text-muted text-sm">{t("codeSent", { to: otp.sent_to })}</p>
        <Field label={t("code")} htmlFor="otp-code" required>
          <Input
            id="otp-code"
            inputMode="numeric"
            autoComplete="one-time-code"
            dir="ltr"
            value={code}
            onChange={(e) => setCode(e.target.value)}
            maxLength={8}
            required
            className="max-w-48 text-center tracking-[0.4em]"
          />
        </Field>
        <div className="flex gap-2">
          <Button
            type="submit"
            variant={kind === "delete" ? "danger" : "primary"}
            disabled={code.trim().length < 4 || verify.isPending}
          >
            {kind === "delete" ? t("confirmDelete") : t("confirmExport")}
          </Button>
          <Button type="button" variant="ghost" onClick={() => setOtp(null)}>
            <Undo2 aria-hidden />
            {t("back")}
          </Button>
        </div>
      </form>
    );
  }
  return (
    <div className="flex flex-col gap-3">
      <p className="text-muted text-sm">{t("hint")}</p>
      <div className="flex flex-wrap gap-2">
        <Button
          variant="outline"
          onClick={() => request.mutate("export")}
          disabled={request.isPending}
        >
          <Download aria-hidden />
          {t("export")}
        </Button>
        <Button
          variant="ghost"
          className="text-danger"
          onClick={() => request.mutate("delete")}
          disabled={request.isPending}
        >
          <Trash2 aria-hidden />
          {t("delete")}
        </Button>
      </div>
    </div>
  );
}

function UpdateInfo({
  onSave,
  pending,
}: {
  onSave: (headline: string, city: string) => void;
  pending: boolean;
}) {
  const t = useTranslations("prefs.update");
  const [headline, setHeadline] = useState("");
  const [city, setCity] = useState("");
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (headline.trim() || city.trim()) onSave(headline.trim(), city.trim());
  };
  return (
    <form onSubmit={submit} className="flex flex-col gap-3">
      <p className="text-muted text-sm">{t("hint")}</p>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label={t("headline")} htmlFor="up-headline">
          <Input
            id="up-headline"
            value={headline}
            onChange={(e) => setHeadline(e.target.value)}
            maxLength={300}
          />
        </Field>
        <Field label={t("city")} htmlFor="up-city">
          <Input
            id="up-city"
            value={city}
            onChange={(e) => setCity(e.target.value)}
            maxLength={100}
          />
        </Field>
      </div>
      <Button
        type="submit"
        variant="outline"
        className="w-fit"
        disabled={(!headline.trim() && !city.trim()) || pending}
      >
        <Check aria-hidden />
        {t("submit")}
      </Button>
    </form>
  );
}

export function PreferencesPage({ token }: { token: string }) {
  const t = useTranslations("prefs");
  const f = useFormat();
  const client = useQueryClient();
  const query = useQuery({
    queryKey: ["prefs", token],
    queryFn: async () => (await getJson<Page>(`/v1/public/preferences/${token}`)).data,
    retry: false,
  });
  const act = useAction({
    mutationFn: (body: Action) => sendJson<Page>("POST", `/v1/public/preferences/${token}`, body),
    onSuccess: (page, body) => {
      client.setQueryData(["prefs", token], page);
      toast.success(t(`done.${body.action}`));
    },
  });
  if (query.isLoading) {
    return (
      <PublicShell>
        <Skeleton className="rounded-card h-96" />
      </PublicShell>
    );
  }
  if (query.error instanceof ApiError || !query.data) {
    return (
      <PublicShell>
        <Card className="shadow-glow flex flex-col items-center gap-4 p-8 text-center">
          <FileQuestion className="text-muted size-12" aria-hidden />
          <h1 className="text-xl font-bold">{t("invalidTitle")}</h1>
          <p className="text-muted max-w-md text-sm">{t("invalidBody")}</p>
          <Link href="/p" className={buttonVariants({ variant: "primary" })}>
            <LinkIcon aria-hidden />
            {t("newLink")}
          </Link>
        </Card>
      </PublicShell>
    );
  }
  const page = query.data;
  const anySubscribed = page.channels.some((c) => c.state === "subscribed");
  return (
    <PublicShell>
      <div className="flex flex-col gap-4">
        <section className="flex flex-col gap-3 py-2">
          <h1 className="text-2xl font-bold tracking-tight text-balance sm:text-3xl">
            {t("title", { org: page.org_name })}
          </h1>
          <p className="rounded-card border-sky/30 bg-sky/10 flex items-start gap-2 border p-4 text-sm leading-7 text-pretty">
            <Info className="dark:text-sky mt-1 size-4 shrink-0 text-sky-700" aria-hidden />
            {page.provenance}
          </p>
          {page.campaign_name ? (
            <p className="text-muted text-xs">{t("aboutCampaign", { name: page.campaign_name })}</p>
          ) : null}
        </section>
        {page.re_permission_requested && !page.consent_given ? (
          <Card className="border-violet/30 flex flex-col gap-4 p-5 sm:p-6">
            <h2 className="flex items-center gap-2 text-base font-bold">
              <Heart className="text-violet size-5" aria-hidden />
              {t("consent.title", { org: page.org_name })}
            </h2>
            <p className="text-muted text-sm">{t("consent.body")}</p>
            <div className="flex flex-wrap gap-2">
              <Button
                variant="primary"
                onClick={() => act.mutate({ action: "consent" })}
                disabled={act.isPending}
              >
                <Check aria-hidden />
                {t("consent.yes")}
              </Button>
              <Button
                variant="ghost"
                onClick={() => act.mutate({ action: "unsubscribe_all" })}
                disabled={act.isPending}
              >
                <X aria-hidden />
                {t("consent.no")}
              </Button>
            </div>
          </Card>
        ) : null}
        {page.consent_given ? (
          <p className="rounded-control bg-success/10 text-success-700 dark:text-success-300 px-3 py-2 text-sm">
            {t("consent.given")}
          </p>
        ) : null}
        <Block
          icon={<Mail className="text-accent size-5" aria-hidden />}
          title={t("channels.title")}
        >
          <ul className="flex flex-col gap-3">
            {page.channels.map((c) => {
              const Icon = c.channel === "sms" ? MessageSquare : Mail;
              const on = c.state === "subscribed";
              return (
                <li
                  key={c.channel}
                  className="rounded-control border-line flex items-center justify-between gap-3 border p-3"
                >
                  <span className="flex min-w-0 items-center gap-3">
                    <Icon className="text-muted size-5 shrink-0" aria-hidden />
                    <span className="min-w-0">
                      <span className="block text-sm font-medium">
                        {t(`channels.${c.channel}`)}
                      </span>
                      {c.masked ? (
                        <span className="latin text-muted block truncate text-xs" dir="ltr">
                          {c.masked}
                        </span>
                      ) : null}
                    </span>
                  </span>
                  <span className="flex items-center gap-2">
                    <Badge tone={on ? "success" : c.state === "snoozed" ? "copper" : "neutral"}>
                      {t(`channels.state.${c.state}`)}
                    </Badge>
                    {c.state !== "unavailable" ? (
                      <Switch
                        checked={on}
                        disabled={act.isPending}
                        onCheckedChange={(v) =>
                          act.mutate({
                            action: v ? "resubscribe" : "unsubscribe",
                            channel: c.channel as "email" | "sms",
                          })
                        }
                        aria-label={t("channels.toggle", { channel: t(`channels.${c.channel}`) })}
                      />
                    ) : null}
                  </span>
                </li>
              );
            })}
          </ul>
          {anySubscribed ? (
            <Button
              variant="outline"
              className="text-danger w-fit"
              onClick={() => act.mutate({ action: "unsubscribe_all" })}
              disabled={act.isPending}
            >
              <BellOff aria-hidden />
              {t("channels.all")}
            </Button>
          ) : null}
        </Block>
        <Block
          icon={<CalendarClock className="text-copper size-5" aria-hidden />}
          title={t("snooze.title")}
        >
          {page.snoozed_until ? (
            <p className="text-sm">{t("snooze.until", { date: f.date(page.snoozed_until) })}</p>
          ) : (
            <p className="text-muted text-sm">{t("snooze.hint")}</p>
          )}
          <div className="flex flex-wrap gap-2">
            {([3, 6, 12] as const).map((m) => (
              <Button
                key={m}
                variant="soft"
                onClick={() => act.mutate({ action: "snooze", months: m })}
                disabled={act.isPending}
              >
                <Clock aria-hidden />
                {t("snooze.months", { count: m })}
              </Button>
            ))}
          </div>
        </Block>
        <Block
          icon={<UserPen className="text-accent size-5" aria-hidden />}
          title={t("update.title")}
        >
          <UpdateInfo
            pending={act.isPending}
            onSave={(headline, city) =>
              act.mutate({ action: "update_info", headline: headline || null, city: city || null })
            }
          />
        </Block>
        <Block
          icon={<Download className="text-accent size-5" aria-hidden />}
          title={t("data.title")}
        >
          <DataRequest token={token} />
        </Block>
      </div>
    </PublicShell>
  );
}
