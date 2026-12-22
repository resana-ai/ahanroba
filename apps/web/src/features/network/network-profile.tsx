"use client";

import { Badge } from "@resana/ui/badge";
import { Button, buttonVariants } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { EmptyState, ErrorState, Skeleton } from "@resana/ui/feedback";
import { Field } from "@resana/ui/field";
import { Textarea } from "@resana/ui/input";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  Building2,
  CheckCircle2,
  FileText,
  Gauge,
  Globe2,
  Mail,
  MapPin,
  RotateCcw,
  Send,
  ShieldCheck,
  Star,
} from "lucide-react";
import { useTranslations } from "next-intl";
import { type FormEvent, useState } from "react";

import { Refine } from "@/components/refine";
import { useSession } from "@/components/shell/session-context";
import { Link } from "@/i18n/navigation";
import { ApiError, getJson, type Schemas, sendJson } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useAction } from "@/lib/use-api";

type Profile = Schemas["NetworkProfileOut"];
type Request = Schemas["ContactRequestOut"];

const LINK = /(https?:\/\/|www\.)\S+/i;

function RequestForm({ profileId, onSent }: { profileId: string; onSent: (r: Request) => void }) {
  const t = useTranslations("network");
  const [message, setMessage] = useState("");
  const hasLink = LINK.test(message);
  const send = useAction({
    mutationFn: () =>
      sendJson<Request>("POST", "/v1/network/contact-requests", {
        profile_id: profileId,
        message: message.trim(),
      }),
    invalidate: [["contact-requests"]],
    success: t("requestSent"),
    onSuccess: onSent,
  });
  const valid = message.trim().length >= 10 && message.length <= 500 && !hasLink;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (valid) send.mutate(undefined);
  };
  return (
    <form onSubmit={submit} className="flex flex-col gap-3">
      <Field
        label={t("messageLabel")}
        htmlFor="cr-message"
        hint={t("messageHint")}
        error={hasLink ? t("noLinks") : undefined}
        required
      >
        <Textarea
          id="cr-message"
          rows={5}
          value={message}
          onChange={(e) => setMessage(e.target.value)}
          maxLength={500}
          placeholder={t("messagePlaceholder")}
        />
      </Field>
      <Refine
        maxLength={500}
        surface="contact_request"
        field="Request to contact a person, at most 500 characters and without links"
        actions={["clearer", "shorten", "friendly", "fix"]}
        value={message}
        onChange={setMessage}
      />
      <div className="flex items-center justify-between gap-2">
        <span className="num text-muted text-xs" aria-live="polite">
          {t("chars", { count: message.length })}
        </span>
        <Button type="submit" variant="primary" disabled={!valid || send.isPending}>
          <Send aria-hidden />
          {t("sendRequest")}
        </Button>
      </div>
    </form>
  );
}

export function NetworkProfilePage({ profileId }: { profileId: string }) {
  const t = useTranslations("network");
  const tt = useTranslations("talent");
  const tc = useTranslations("common");
  const f = useFormat();
  const { atLeast } = useSession();
  const [sent, setSent] = useState<Request | null>(null);
  const query = useQuery({
    queryKey: ["network-profile", profileId],
    queryFn: async () => (await getJson<Profile>(`/v1/network/profiles/${profileId}`)).data,
    retry: false,
    staleTime: Infinity,
  });
  const back = (
    <Link
      href="/search"
      className="text-muted hover:text-fg inline-flex w-fit items-center gap-1 text-sm"
    >
      <ArrowRight className="size-4 ltr:rotate-180" aria-hidden />
      {t("backToSearch")}
    </Link>
  );
  if (query.isLoading) return <Skeleton className="rounded-card h-96" />;
  if (query.error instanceof ApiError) {
    const slug = query.error.slug;
    return (
      <div className="flex flex-col gap-4">
        {back}
        <EmptyState
          art="search"
          title={
            slug === "network-quota-exhausted"
              ? t("quotaTitle")
              : slug === "not-found"
                ? t("goneTitle")
                : t("errorTitle")
          }
          description={
            slug === "network-quota-exhausted"
              ? t("quotaBody")
              : slug === "not-found"
                ? t("goneBody")
                : (query.error.problem.detail ?? undefined)
          }
          action={
            <Link href="/search" className={buttonVariants({ variant: "outline" })}>
              {t("backToSearch")}
            </Link>
          }
        />
      </div>
    );
  }
  if (!query.data)
    return (
      <ErrorState
        title={t("errorTitle")}
        action={
          <Button onClick={() => query.refetch()}>
            <RotateCcw aria-hidden />
            {tc("retry")}
          </Button>
        }
      />
    );
  const p = query.data;
  const status = sent?.status ?? p.request_status;
  return (
    <div className="flex flex-col gap-5">
      {back}
      <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_24rem]">
        <Card className="relative overflow-hidden p-6">
          <div className="flex items-start gap-4">
            <span className="bg-flow rtl:bg-flow-rtl flex size-14 shrink-0 items-center justify-center rounded-full text-white">
              <Globe2 className="size-7" aria-hidden />
            </span>
            <div className="flex min-w-0 flex-col gap-1.5">
              <Badge tone="violet" className="w-fit">
                {t("badge")}
              </Badge>
              <h1 className="text-2xl font-bold tracking-tight">{p.headline ?? t("anonymous")}</h1>
              <p className="text-muted flex flex-wrap items-center gap-x-3 text-sm">
                {p.city ? (
                  <span className="inline-flex items-center gap-1">
                    <MapPin className="size-3.5" aria-hidden />
                    {p.city}
                  </span>
                ) : null}
                {p.remote_ok ? <span className="text-accent">{tt("remote")}</span> : null}
                {p.experience_years != null ? (
                  <span className="num">{tt("years", { count: p.experience_years })}</span>
                ) : null}
              </p>
            </div>
          </div>
          <div className="mt-6 flex flex-col gap-5">
            {p.summary ? (
              <section>
                <h2 className="text-muted mb-1 text-sm font-bold">
                  <FileText
                    aria-hidden
                    className="text-muted me-2 inline-block size-4 shrink-0 align-[-0.15em]"
                  />
                  {tt("summary")}
                </h2>
                <p className="text-sm leading-7 whitespace-pre-line">{p.summary}</p>
              </section>
            ) : null}
            {p.skills.length ? (
              <section>
                <h2 className="text-muted mb-1.5 text-sm font-bold">
                  <Star
                    aria-hidden
                    className="text-muted me-2 inline-block size-4 shrink-0 align-[-0.15em]"
                  />
                  {tt("skills")}
                </h2>
                <ul className="flex flex-wrap gap-1.5">
                  {p.skills.map((s) => (
                    <li
                      key={s}
                      className="latin bg-sky/10 dark:text-sky rounded-full px-2.5 py-1 text-xs font-medium text-sky-700"
                    >
                      {s}
                    </li>
                  ))}
                </ul>
              </section>
            ) : null}
            {p.industries.length ? (
              <section>
                <h2 className="text-muted mb-1.5 text-sm font-bold">
                  <Building2
                    aria-hidden
                    className="text-muted me-2 inline-block size-4 shrink-0 align-[-0.15em]"
                  />
                  {tt("industries")}
                </h2>
                <ul className="flex flex-wrap gap-1.5">
                  {p.industries.map((s) => (
                    <li key={s}>
                      <Badge tone="violet">{s}</Badge>
                    </li>
                  ))}
                </ul>
              </section>
            ) : null}
          </div>
          <p className="rounded-control bg-surface-2 text-muted mt-6 flex items-start gap-2 px-3 py-2 text-xs">
            <ShieldCheck className="text-accent mt-0.5 size-4 shrink-0" aria-hidden />
            {t("privacy")}
          </p>
        </Card>
        <aside className="flex flex-col gap-4">
          <Card>
            <CardHeader>
              <CardTitle icon={<Gauge aria-hidden />}>{t("quota")}</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-1 text-sm">
              <p>{p.charged ? t("charged") : t("notCharged")}</p>
              <p className="num text-muted">{t("viewsRemaining", { count: p.views_remaining })}</p>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle icon={<Mail aria-hidden />}>{t("contactRequest")}</CardTitle>
              <p className="text-muted text-xs">{t("contactRequestHint")}</p>
            </CardHeader>
            <CardContent>
              {status ? (
                <div className="flex flex-col gap-2 text-sm">
                  <p className="flex items-center gap-2 font-medium">
                    <CheckCircle2 className="text-success size-4" aria-hidden />
                    {t(`requestStatus.${status}`)}
                  </p>
                  {sent ? (
                    <p className="text-muted text-xs">
                      {t("expiresAt", { date: f.date(sent.expires_at) })}
                    </p>
                  ) : null}
                  <Link href="/network" className="text-accent text-xs hover:underline">
                    {t("allRequests")}
                  </Link>
                </div>
              ) : atLeast("recruiter") ? (
                <RequestForm profileId={profileId} onSent={setSent} />
              ) : (
                <p className="text-muted text-sm">{t("recruiterOnly")}</p>
              )}
            </CardContent>
          </Card>
        </aside>
      </div>
    </div>
  );
}
