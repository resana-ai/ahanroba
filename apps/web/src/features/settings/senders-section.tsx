"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { EmptyState, Skeleton } from "@resana/ui/feedback";
import { Input } from "@resana/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@resana/ui/select";
import { useQuery } from "@tanstack/react-query";
import { Check, ExternalLink, Globe2, Mail, MessageSquare, Plus } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { useSession } from "@/components/shell/session-context";
import { api, type Schemas, sendJson } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useAction } from "@/lib/use-api";

import { Section } from "./parts";

type Sender = Schemas["SenderOut"];

const WARMUP = [20, 50, 100, 200];
const ICON = { mailbox: Mail, resana_domain: Globe2, sms: MessageSquare } as const;

function SenderCard({ sender, canEdit }: { sender: Sender; canEdit: boolean }) {
  const t = useTranslations("settings.senders");
  const f = useFormat();
  const [cap, setCap] = useState(sender.daily_cap);
  const patch = useAction({
    mutationFn: (body: Record<string, number>) =>
      sendJson<Sender>("PATCH", `/v1/senders/${sender.id}`, body, {
        "If-Match": `"${sender.version}"`,
      }),
    invalidate: [["senders"]],
    success: t("saved"),
  });
  const Icon = ICON[sender.type as keyof typeof ICON] ?? Mail;
  const tone =
    sender.health === "healthy" ? "success" : sender.health === "suspended" ? "danger" : "copper";
  return (
    <Card className="flex flex-col gap-4 p-5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex min-w-0 items-center gap-3">
          <span className="bg-accent-soft text-accent flex size-10 shrink-0 items-center justify-center rounded-xl">
            <Icon className="size-5" aria-hidden />
          </span>
          <div className="min-w-0">
            <p className="truncate font-bold">{sender.name}</p>
            {sender.address ? (
              <p className="latin text-muted truncate text-xs" dir="ltr">
                {sender.address}
              </p>
            ) : null}
          </div>
        </div>
        <span className="flex flex-wrap gap-1.5">
          <Badge>{t(`type.${sender.type}`)}</Badge>
          <Badge tone={tone}>{t(`health.${sender.health}`)}</Badge>
        </span>
      </div>
      <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
        <div>
          <dt className="text-muted text-xs">{t("sent7d")}</dt>
          <dd className="num font-bold">{f.n(sender.sent_7d)}</dd>
        </div>
        <div>
          <dt className="text-muted text-xs">{t("unsubRate")}</dt>
          <dd className="num font-bold">{f.pct(sender.unsub_rate_7d, 2)}</dd>
        </div>
        <div>
          <dt className="text-muted text-xs">{t("complaintRate")}</dt>
          <dd className="num font-bold">{f.pct(sender.complaint_rate_7d, 2)}</dd>
        </div>
        <div>
          <dt className="text-muted text-xs">{t("bounceRate")}</dt>
          <dd className="num font-bold">{f.pct(sender.bounce_rate_7d, 2)}</dd>
        </div>
      </dl>
      {sender.type === "mailbox" ? (
        <div className="flex flex-col gap-1.5">
          <p className="text-muted text-xs">{t("warmup", { stage: sender.warmup_stage + 1 })}</p>
          <ol className="flex gap-1" aria-label={t("warmupLabel")}>
            {WARMUP.map((n, i) => (
              <li
                key={n}
                className={`num flex-1 rounded-full px-2 py-1 text-center text-[0.7rem] ${i <= sender.warmup_stage ? "bg-flow rtl:bg-flow-rtl text-white" : "bg-surface-2 text-muted"}`}
              >
                {f.n(n)}
              </li>
            ))}
          </ol>
        </div>
      ) : null}
      {canEdit ? (
        <div className="flex flex-wrap items-end gap-2">
          <label className="text-muted flex flex-col gap-1 text-xs" htmlFor={`cap-${sender.id}`}>
            {t("dailyCap")}
            <Input
              id={`cap-${sender.id}`}
              type="number"
              min={1}
              max={2000}
              value={cap}
              onChange={(e) => setCap(Number(e.target.value))}
              className="h-9 w-32"
            />
          </label>
          <Button
            size="sm"
            variant="outline"
            disabled={cap === sender.daily_cap || patch.isPending}
            onClick={() => patch.mutate({ daily_cap: cap })}
          >
            <Check aria-hidden />
            {t("saveCap")}
          </Button>
          {sender.health === "suspended" ? (
            <p className="text-danger text-xs">{t("suspendedHint")}</p>
          ) : null}
        </div>
      ) : null}
    </Card>
  );
}

export function SendersSection({ coreUrl }: { coreUrl: string }) {
  const t = useTranslations("settings.senders");
  const { isAdmin, atLeast } = useSession();
  const senders = useQuery({
    queryKey: ["senders"],
    queryFn: async () => (await api.GET("/v1/senders")).data ?? [],
  });
  const connections = useQuery({
    queryKey: ["sender-connections"],
    enabled: atLeast("recruiter"),
    queryFn: async () => (await api.GET("/v1/senders/connections")).data ?? [],
  });
  const [connectionId, setConnectionId] = useState("");
  const create = useAction({
    mutationFn: (body: Record<string, string>) => sendJson<Sender>("POST", "/v1/senders", body),
    invalidate: [["senders"], ["sender-connections"]],
    success: t("created"),
    onSuccess: () => setConnectionId(""),
  });
  const free = (connections.data ?? []).filter((c) => !c.in_use && c.status === "connected");
  const hasOrgDomain = (senders.data ?? []).some((s) => s.type === "resana_domain");
  const hasSms = (senders.data ?? []).some((s) => s.type === "sms");
  return (
    <div className="flex flex-col gap-5">
      <Section title={t("title")} description={t("hint")}>
        {senders.isLoading ? <Skeleton className="rounded-card h-40" /> : null}
        {senders.data?.length === 0 ? (
          <EmptyState art="inbox" title={t("empty")} description={t("emptyBody")} />
        ) : null}
        <div className="grid gap-4 xl:grid-cols-2">
          {senders.data?.map((s) => (
            <SenderCard key={s.id} sender={s} canEdit={isAdmin} />
          ))}
        </div>
      </Section>
      {atLeast("recruiter") ? (
        <Section title={t("addTitle")} description={t("addHint")}>
          {free.length ? (
            <div className="flex flex-wrap items-end gap-2">
              <div className="flex min-w-64 flex-1 flex-col gap-1">
                <label htmlFor="new-sender" className="text-sm font-medium">
                  {t("mailbox")}
                </label>
                <Select value={connectionId} onValueChange={setConnectionId}>
                  <SelectTrigger id="new-sender">
                    <SelectValue placeholder={t("pickMailbox")} />
                  </SelectTrigger>
                  <SelectContent>
                    {free.map((c) => (
                      <SelectItem key={c.connection_id} value={c.connection_id}>
                        {c.display_name ? `${c.display_name} · ` : ""}
                        {c.address}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <Button
                variant="primary"
                disabled={!connectionId || create.isPending}
                onClick={() => create.mutate({ type: "mailbox", connection_id: connectionId })}
              >
                <Plus aria-hidden />
                {t("addMailbox")}
              </Button>
            </div>
          ) : (
            <p className="text-muted text-sm">{t("noMailboxes")}</p>
          )}
          <a
            href={`${coreUrl}/account`}
            target="_blank"
            rel="noopener noreferrer"
            className="text-accent inline-flex w-fit items-center gap-1 text-sm hover:underline"
          >
            {t("connectInResana")}
            <ExternalLink className="size-3.5" aria-hidden />
          </a>
          {isAdmin && (!hasOrgDomain || !hasSms) ? (
            <div className="border-line flex flex-wrap gap-2 border-t pt-4">
              {!hasOrgDomain ? (
                <Button
                  variant="outline"
                  onClick={() => create.mutate({ type: "resana_domain" })}
                  disabled={create.isPending}
                >
                  <Globe2 aria-hidden />
                  {t("addDomain")}
                </Button>
              ) : null}
              {!hasSms ? (
                <Button
                  variant="outline"
                  onClick={() => create.mutate({ type: "sms" })}
                  disabled={create.isPending}
                >
                  <MessageSquare aria-hidden />
                  {t("addSms")}
                </Button>
              ) : null}
            </div>
          ) : null}
        </Section>
      ) : null}
    </div>
  );
}
