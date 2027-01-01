"use client";

import { Badge } from "@resana/ui/badge";
import { Button, buttonVariants } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { cn } from "@resana/ui/cn";
import { Avatar, EmptyState, Skeleton } from "@resana/ui/feedback";
import { Field } from "@resana/ui/field";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@resana/ui/select";
import { useQuery } from "@tanstack/react-query";
import {
  AlertCircle,
  ArrowRight,
  Mail,
  Megaphone,
  MessageSquare,
  Send,
  UserRound,
  X,
} from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";

import { DateField } from "@/components/date-field";
import { LoadMore } from "@/components/data/load-more";
import { PageHeader } from "@/components/page-header";
import { useSession } from "@/components/shell/session-context";
import { Link } from "@/i18n/navigation";
import { ApiError, getJson, qs, type Schemas, sendJson } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useMemberName, useMembers } from "@/lib/members";
import { type Page, usePaged } from "@/lib/paged";
import { tehranDay } from "@/lib/tehran-time";
import { useAction } from "@/lib/use-api";

type Reply = Schemas["ReplyOut"];
type Thread = Schemas["ReplyThread"];

const CLASSES = [
  "interested",
  "not_now",
  "not_interested",
  "unsubscribe",
  "auto_reply",
  "other",
] as const;
const FILTERS = ["", "needs_review", ...CLASSES] as const;
const TONE: Record<string, "success" | "sky" | "neutral" | "danger" | "copper" | "violet"> = {
  interested: "success",
  not_now: "sky",
  not_interested: "neutral",
  unsubscribe: "danger",
  auto_reply: "violet",
  other: "copper",
};

function ClassBadge({ reply }: { reply: Reply }) {
  const t = useTranslations("inbox");
  const klass = reply.human_override ?? reply.reply_class;
  return (
    <span className="flex items-center gap-1">
      <Badge tone={TONE[klass] ?? "neutral"}>
        {t.has(`class.${klass}`) ? t(`class.${klass}`) : klass}
      </Badge>
      {reply.needs_review && !reply.human_override ? (
        <Badge tone="copper">
          <AlertCircle aria-hidden />
          {t("needsReview")}
        </Badge>
      ) : null}
    </span>
  );
}

function ThreadView({ id, onClose }: { id: string; onClose: () => void }) {
  const t = useTranslations("inbox");
  const tcon = useTranslations("contact.channel");
  const tc = useTranslations("common");
  const locale = useLocale();
  const f = useFormat();
  const members = useMembers();
  const memberName = useMemberName();
  const { atLeast } = useSession();
  const [snooze, setSnooze] = useState("");
  const [choice, setChoice] = useState({ date: "", key: "" });
  const thread = useQuery({
    queryKey: ["reply", id],
    queryFn: async () => (await getJson<Thread>(`/v1/inbox/${id}`)).data,
  });
  const classify = useAction({
    mutationFn: (klass: string) =>
      sendJson<Reply>("POST", `/v1/inbox/${id}/classify`, {
        reply_class: klass,
        snooze_until: klass === "not_now" && snooze ? snooze : null,
      }),
    invalidate: [["inbox"], ["reply", id], ["tasks"]],
    success: t("reclassified"),
  });
  const confirm = useAction({
    mutationFn: async ({ date, key }: typeof choice) => {
      const receipt = await sendJson<{ return_date: string }>(
        "POST",
        `/v1/inbox/${id}/confirm-return`,
        { return_date: date },
        { "Idempotency-Key": key },
      );
      if (receipt?.return_date !== date) throw new Error("Unconfirmed return date");
      return receipt;
    },
    invalidate: [["inbox"], ["reply", id], ["campaign-enrollments", thread.data?.campaign_id]],
  });
  const assign = useAction({
    mutationFn: (assignee: string) =>
      sendJson<Reply>("POST", `/v1/inbox/${id}/assign`, { assignee_id: assignee }),
    invalidate: [["inbox"], ["reply", id]],
    success: t("assigned"),
  });
  if (thread.isLoading) return <Skeleton className="rounded-card h-full min-h-96" />;
  if (!thread.data) return null;
  const r = thread.data;
  const current = r.human_override ?? r.reply_class;
  const canWrite = atLeast("recruiter");
  const confirmed = r.confirmed_return_date ?? confirm.data?.return_date;
  const review = current === "auto_reply" && r.needs_review && !confirmed && r.return_window;
  const busy = classify.isPending || confirm.isPending;
  const returnError = confirm.error instanceof ApiError ? confirm.error.status : undefined;
  return (
    <Card className="flex h-full flex-col gap-4 p-5" aria-live="polite">
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 items-center gap-3">
          <Avatar name={r.display_name ?? "?"} size={44} />
          <div className="min-w-0">
            <Link
              href={`/talent/${r.talent_id}`}
              className="hover:text-accent block truncate text-lg font-bold hover:underline"
            >
              {r.display_name ?? r.talent_id}
            </Link>
            <p className="text-muted truncate text-xs">
              {r.campaign_name ? (
                <Link href={`/campaigns/${r.campaign_id}`} className="hover:underline">
                  {r.campaign_name}
                </Link>
              ) : (
                t("direct")
              )}{" "}
              · {tcon.has(r.channel) ? tcon(r.channel) : r.channel} · {f.date(r.received_at, true)}
            </p>
          </div>
        </div>
        <Button
          size="icon-sm"
          variant="ghost"
          onClick={onClose}
          aria-label={tc("close")}
          className="lg:hidden"
        >
          <X aria-hidden />
        </Button>
      </div>
      <ClassBadge reply={r} />
      <p className="text-muted text-xs">{t("confidence", { value: f.pct(r.confidence) })}</p>
      <ol className="flex flex-col gap-3">
        {(
          r.outbound as {
            step: number | null;
            channel: string;
            status: string;
            at: string;
            preview: string | null;
          }[]
        ).map((m) => (
          <li key={`${m.step}-${m.at}`} className="flex flex-col items-end gap-1">
            <div className="rounded-card bg-accent-soft max-w-[85%] rounded-se-sm px-4 py-2 text-sm">
              <p className="text-muted mb-1 flex items-center gap-1 text-xs">
                <Send className="size-3" aria-hidden />
                {m.step === null ? t("direct") : t("ourStep", { n: m.step })} · {f.date(m.at, true)}
              </p>
              {m.preview ? (
                <p className="line-clamp-4 whitespace-pre-line">{m.preview}</p>
              ) : (
                <p className="text-muted">{t(`messageStatus.${m.status}`)}</p>
              )}
            </div>
          </li>
        ))}
        <li className="flex flex-col items-start gap-1">
          <div
            className="rounded-card border-line bg-surface-2 max-w-[85%] rounded-ss-sm border px-4 py-3 text-sm leading-7 whitespace-pre-line"
            dir="auto"
          >
            {r.body ?? t("noBody")}
          </div>
        </li>
      </ol>
      {confirmed && current === "auto_reply" ? (
        <p role="status" className="text-sm font-medium">
          {t("returnConfirmed", { date: f.date(`${confirmed}T12:00:00`) })}
        </p>
      ) : null}
      {canWrite ? (
        <div className="border-line mt-auto flex flex-col gap-4 border-t pt-4">
          {review ? (
            <div className="bg-surface-2 rounded-card flex flex-col items-start gap-3 p-3">
              <Field
                label={t("returnDate")}
                htmlFor="return-date"
                hint={t("returnHint", {
                  first: f.date(`${review.first}T12:00:00`),
                  last: f.date(`${review.last}T12:00:00`),
                })}
              >
                <DateField
                  id="return-date"
                  label={t("returnDate")}
                  value={choice.date}
                  min={review.first}
                  max={review.last}
                  disabled={busy}
                  onChange={(date) => {
                    confirm.reset();
                    setChoice({ date, key: crypto.randomUUID() });
                  }}
                />
              </Field>
              <Button
                type="button"
                variant="primary"
                disabled={busy || choice.date < review.first || choice.date > review.last}
                onClick={() => confirm.mutate(choice)}
              >
                {t("confirmReturn")}
              </Button>
              {confirm.isError ? (
                <p role="alert" className="text-danger text-sm">
                  {returnError === 409 || returnError === 423
                    ? t("returnBlocked")
                    : returnError === 422
                      ? t("returnInvalid")
                      : t("returnRetry")}
                </p>
              ) : null}
            </div>
          ) : null}
          <fieldset>
            <legend className="mb-2 text-sm font-medium">{t("reclassify")}</legend>
            <div className="flex flex-wrap gap-1.5">
              {CLASSES.map((k) => (
                <Button
                  key={k}
                  size="sm"
                  variant={k === current ? "soft" : "outline"}
                  aria-pressed={k === current}
                  onClick={() => classify.mutate(k)}
                  disabled={busy || (k === "auto_reply" && Boolean(review))}
                >
                  {t(`class.${k}`)}
                </Button>
              ))}
            </div>
            <div className="mt-3 max-w-56">
              <Field label={t("snoozeUntil")} htmlFor="snooze" hint={t("snoozeHint")}>
                <DateField id="snooze" value={snooze} onChange={setSnooze} min={tehranDay()} />
              </Field>
            </div>
          </fieldset>
          <Field label={t("assignee")} htmlFor="assignee">
            <Select value={r.assignee_id ?? ""} onValueChange={(v) => assign.mutate(v)}>
              <SelectTrigger id="assignee" className="max-w-72">
                <SelectValue placeholder={t("unassigned")} />
              </SelectTrigger>
              <SelectContent>
                {(members.data ?? []).map((m) => (
                  <SelectItem key={m.user_id} value={m.user_id}>
                    {locale === "en" ? m.name_en || m.name : m.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </Field>
          {r.assignee_id ? (
            <p className="text-muted text-xs">
              {t("assignedTo", { name: memberName(r.assignee_id) ?? "" })}
            </p>
          ) : null}
        </div>
      ) : null}
    </Card>
  );
}

export function InboxPage() {
  const t = useTranslations("inbox");
  const tc = useTranslations("common");
  const f = useFormat();
  const params = useSearchParams();
  const { user } = useSession();
  const [klass, setKlass] = useState<string>(params.get("class") ?? "");
  const [mine, setMine] = useState(false);
  const campaignId = params.get("campaign") ?? "";
  const [selected, setSelected] = useState<string | null>(null);
  const filters = { class: klass, campaign_id: campaignId, assignee: mine ? user.sub : "" };
  const list = usePaged<Reply>(
    ["inbox", filters],
    async (cursor) =>
      (await getJson<Page<Reply>>(`/v1/inbox${qs({ ...filters, cursor, limit: 30 })}`)).data,
  );
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <div className="flex flex-wrap gap-1.5" role="group" aria-label={t("filter")}>
          {FILTERS.map((k) => (
            <Button
              key={k || "all"}
              size="sm"
              variant={klass === k ? "soft" : "ghost"}
              aria-pressed={klass === k}
              onClick={() => setKlass(k)}
            >
              {k === "" ? tc("all") : k === "needs_review" ? t("needsReview") : t(`class.${k}`)}
            </Button>
          ))}
        </div>
        <Button
          size="sm"
          variant={mine ? "soft" : "outline"}
          aria-pressed={mine}
          onClick={() => setMine(!mine)}
          className="ms-auto"
        >
          <UserRound aria-hidden />
          {t("mine")}
        </Button>
      </div>
      {campaignId ? (
        <p className="text-muted mb-3 flex items-center gap-2 text-xs">
          {t("filteredByCampaign")}
          <Link href="/inbox" className="text-accent hover:underline">
            {tc("clear")}
          </Link>
        </p>
      ) : null}
      <div className="grid gap-4 lg:grid-cols-[minmax(0,26rem)_minmax(0,1fr)]">
        <div className={cn("flex flex-col gap-2", selected && "hidden lg:flex")}>
          {list.isLoading
            ? [0, 1, 2, 3].map((i) => <Skeleton key={i} className="rounded-card h-24" />)
            : null}
          {!list.isLoading && list.items.length === 0 ? (
            <EmptyState
              art="inbox"
              title={t("empty")}
              description={t("emptyBody")}
              action={
                <Link href="/campaigns" className={buttonVariants({ variant: "outline" })}>
                  <Megaphone aria-hidden />
                  {t("emptyAction")}
                </Link>
              }
            />
          ) : null}
          <ul className="flex flex-col gap-2">
            {list.items.map((r) => {
              const Icon = r.channel === "sms" ? MessageSquare : Mail;
              return (
                <li key={r.id}>
                  <button
                    type="button"
                    onClick={() => setSelected(r.id)}
                    aria-current={selected === r.id ? "true" : undefined}
                    className={cn(
                      "rounded-card border-line bg-surface shadow-soft hover:border-accent/40 flex w-full flex-col gap-1.5 border p-4 text-start transition",
                      selected === r.id && "border-accent ring-accent/20 ring-2",
                      !r.handled && "border-s-sky border-s-4",
                    )}
                  >
                    <span className="flex items-center justify-between gap-2">
                      <span className="flex min-w-0 items-center gap-2 font-bold">
                        <Icon className="text-muted size-4 shrink-0" aria-hidden />
                        <span className="truncate">{r.display_name ?? r.talent_id}</span>
                      </span>
                      <span className="text-muted shrink-0 text-xs">{f.ago(r.received_at)}</span>
                    </span>
                    <span className="text-muted line-clamp-2 text-sm">{r.body ?? t("noBody")}</span>
                    <span className="flex items-center justify-between gap-2">
                      <ClassBadge reply={r} />
                      {r.campaign_name ? (
                        <span className="text-muted truncate text-xs">{r.campaign_name}</span>
                      ) : null}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
          <LoadMore
            hasNext={Boolean(list.hasNextPage)}
            loading={list.isFetchingNextPage}
            onClick={() => list.fetchNextPage()}
          />
        </div>
        <div className={cn("lg:sticky lg:top-20 lg:self-start", !selected && "hidden lg:block")}>
          {selected ? (
            <>
              <Button
                variant="ghost"
                size="sm"
                className="mb-2 lg:hidden"
                onClick={() => setSelected(null)}
              >
                <ArrowRight className="ltr:rotate-180" aria-hidden />
                {t("backToList")}
              </Button>
              <ThreadView key={selected} id={selected} onClose={() => setSelected(null)} />
            </>
          ) : (
            <Card className="text-muted flex min-h-96 items-center justify-center p-8 text-center text-sm">
              {t("pick")}
            </Card>
          )}
        </div>
      </div>
    </>
  );
}
