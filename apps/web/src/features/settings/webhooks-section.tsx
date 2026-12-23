"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Dialog, DialogContent, DialogFooter } from "@resana/ui/dialog";
import { EmptyState, Skeleton } from "@resana/ui/feedback";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { Table, Td, Th, THead, Tr } from "@resana/ui/table";
import { Checkbox, Switch } from "@resana/ui/toggles";
import { useQuery } from "@tanstack/react-query";
import { Check, Copy, KeyRound, Plus, RotateCcw, Send, Trash2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { type FormEvent, useState } from "react";

import { Confirm } from "@/components/data/confirm";
import { api, getJson, type Schemas, sendJson } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useAction } from "@/lib/use-api";

import { Section } from "./parts";

type Endpoint = Schemas["WebhookOut"];
type Delivery = Schemas["WebhookDeliveryOut"];
type EventType = Schemas["WebhookIn"]["event_types"][number];

export const EVENT_TYPES: EventType[] = [
  "ahanroba.pool.stage_changed",
  "ahanroba.campaign.replied",
  "ahanroba.shortlist.ready",
  "ahanroba.talent.imported",
];

const DELIVERY_TONES = { pending: "sky", delivered: "success", failed: "danger" } as const;

function SecretDialog({ secret, onClose }: { secret: string | null; onClose: () => void }) {
  const t = useTranslations("settings.webhooks");
  const tc = useTranslations("common");
  return (
    <Dialog open={Boolean(secret)} onOpenChange={(open) => !open && onClose()}>
      <DialogContent
        title={t("secretTitle")}
        description={t("secretHint")}
        closeLabel={tc("close")}
      >
        <code
          dir="ltr"
          className="rounded-control border-line bg-surface-2 block border p-3 font-mono text-sm break-all"
        >
          {secret}
        </code>
        <DialogFooter>
          <Button variant="outline" onClick={() => secret && navigator.clipboard.writeText(secret)}>
            <Copy aria-hidden />
            {t("copySecret")}
          </Button>
          <Button variant="primary" onClick={onClose}>
            <Check aria-hidden />
            {t("secretSaved")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function Deliveries({ endpoint }: { endpoint: Endpoint }) {
  const t = useTranslations("settings.webhooks");
  const f = useFormat();
  const list = useQuery({
    queryKey: ["webhooks", endpoint.id, "deliveries"],
    queryFn: async () =>
      (await getJson<{ items: Delivery[] }>(`/v1/webhooks/${endpoint.id}/deliveries?limit=20`)).data
        .items,
    refetchInterval: 5000,
  });
  const resend = useAction({
    mutationFn: (id: string) =>
      sendJson<Delivery>("POST", `/v1/webhooks/${endpoint.id}/deliveries/${id}/retry`),
    invalidate: [["webhooks", endpoint.id, "deliveries"]],
    success: t("resent"),
  });
  if (list.isLoading) return <Skeleton className="h-20" />;
  if (!list.data?.length) return <p className="text-muted text-xs">{t("noDeliveries")}</p>;
  return (
    <div className="rounded-control border-line overflow-x-auto border">
      <Table>
        <THead>
          <tr>
            <Th>{t("event")}</Th>
            <Th>{t("status")}</Th>
            <Th>{t("attempts")}</Th>
            <Th>{t("response")}</Th>
            <Th>{t("when")}</Th>
            <Th className="w-12">
              <span className="sr-only">{t("resend")}</span>
            </Th>
          </tr>
        </THead>
        <tbody>
          {list.data.map((d) => (
            <Tr key={d.id}>
              <Td className="font-mono text-xs" dir="ltr">
                {d.event_type}
              </Td>
              <Td>
                <Badge tone={DELIVERY_TONES[d.status]}>{t(`deliveryStatus.${d.status}`)}</Badge>
              </Td>
              <Td className="tabular-nums">{f.n(d.attempts)}</Td>
              <Td className="text-muted text-xs" dir="ltr">
                {d.last_error ?? (d.last_status_code ? `HTTP ${d.last_status_code}` : "—")}
              </Td>
              <Td className="text-muted text-xs whitespace-nowrap">
                {f.ago(d.last_attempt_at ?? d.created_at)}
              </Td>
              <Td>
                {d.status === "pending" ? null : (
                  <Button
                    size="icon-sm"
                    variant="ghost"
                    disabled={resend.isPending}
                    onClick={() => resend.mutate(d.id)}
                    aria-label={t("resend")}
                  >
                    <RotateCcw aria-hidden />
                  </Button>
                )}
              </Td>
            </Tr>
          ))}
        </tbody>
      </Table>
    </div>
  );
}

function EndpointCard({
  endpoint,
  onSecret,
}: {
  endpoint: Endpoint;
  onSecret: (s: string) => void;
}) {
  const t = useTranslations("settings.webhooks");
  const f = useFormat();
  const [open, setOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const toggle = useAction({
    mutationFn: (enabled: boolean) =>
      sendJson<Endpoint>(
        "PATCH",
        `/v1/webhooks/${endpoint.id}`,
        { enabled },
        { "If-Match": `"${endpoint.version}"` },
      ),
    invalidate: [["webhooks"]],
  });
  const test = useAction({
    mutationFn: () => sendJson<Delivery>("POST", `/v1/webhooks/${endpoint.id}/test`),
    invalidate: [["webhooks", endpoint.id, "deliveries"]],
    success: t("testQueued"),
    onSuccess: () => setOpen(true),
  });
  const rotate = useAction({
    mutationFn: () =>
      sendJson<Schemas["WebhookSecretOut"]>("POST", `/v1/webhooks/${endpoint.id}/rotate-secret`),
    invalidate: [["webhooks"]],
    onSuccess: (out) => onSecret(out.secret),
  });
  const remove = useAction({
    mutationFn: () => sendJson<void>("DELETE", `/v1/webhooks/${endpoint.id}`),
    invalidate: [["webhooks"]],
    success: t("deleted"),
    onSuccess: () => setDeleting(false),
  });
  const status = endpoint.enabled
    ? endpoint.failing_since
      ? t("failingSince", { when: f.ago(endpoint.failing_since) })
      : t("active")
    : t(`off.${endpoint.disabled_reason ?? "manual"}`);
  return (
    <li className="rounded-control border-line flex flex-col gap-3 border p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 flex-col gap-1">
          <p className="truncate font-mono text-sm font-bold" dir="ltr">
            {endpoint.url}
          </p>
          {endpoint.description ? (
            <p className="text-muted text-sm">{endpoint.description}</p>
          ) : null}
          <div className="flex flex-wrap gap-1.5">
            {endpoint.event_types.map((e) => (
              <Badge key={e}>{t(`events.${e.replaceAll(".", "_")}`)}</Badge>
            ))}
          </div>
          <p className="text-muted text-xs">
            {status} · {t("secretEnds", { hint: endpoint.secret_hint })}
            {endpoint.previous_secret_expires_at
              ? ` · ${t("previousSecret", { when: f.date(endpoint.previous_secret_expires_at, true) })}`
              : ""}
          </p>
        </div>
        <label className="flex items-center gap-2 text-sm">
          <Switch
            checked={endpoint.enabled}
            disabled={toggle.isPending}
            onCheckedChange={(next) => toggle.mutate(next)}
            aria-label={t("enabled", { url: endpoint.url })}
          />
          {endpoint.enabled ? t("on") : t("offLabel")}
        </label>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button
          size="sm"
          variant="outline"
          disabled={test.isPending}
          onClick={() => test.mutate(undefined)}
        >
          <Send aria-hidden />
          {t("sendTest")}
        </Button>
        <Button size="sm" variant="outline" onClick={() => setOpen((v) => !v)} aria-expanded={open}>
          {open ? t("hideDeliveries") : t("showDeliveries")}
        </Button>
        <Button
          size="sm"
          variant="ghost"
          disabled={rotate.isPending}
          onClick={() => rotate.mutate(undefined)}
        >
          <KeyRound aria-hidden />
          {t("rotate")}
        </Button>
        <Button size="sm" variant="ghost" className="text-danger" onClick={() => setDeleting(true)}>
          <Trash2 aria-hidden />
          {t("delete")}
        </Button>
      </div>
      {open ? <Deliveries endpoint={endpoint} /> : null}
      <Confirm
        open={deleting}
        onOpenChange={setDeleting}
        title={t("delete")}
        description={t("deleteConfirm")}
        confirmLabel={t("delete")}
        danger
        pending={remove.isPending}
        onConfirm={() => remove.mutate(undefined)}
      />
    </li>
  );
}

export function WebhooksSection() {
  const t = useTranslations("settings.webhooks");
  const tc = useTranslations("common");
  const list = useQuery({
    queryKey: ["webhooks"],
    queryFn: async () => (await api.GET("/v1/webhooks")).data ?? [],
  });
  const [url, setUrl] = useState("");
  const [description, setDescription] = useState("");
  const [events, setEvents] = useState<EventType[]>(["ahanroba.pool.stage_changed"]);
  const [secret, setSecret] = useState<string | null>(null);
  const create = useAction({
    mutationFn: () =>
      sendJson<Schemas["WebhookCreated"]>("POST", "/v1/webhooks", {
        url: url.trim(),
        description: description.trim() || null,
        event_types: events,
      }),
    invalidate: [["webhooks"]],
    success: t("created"),
    onSuccess: (out) => {
      setUrl("");
      setDescription("");
      setSecret(out.secret);
    },
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (url.trim() && events.length) create.mutate(undefined);
  };
  const toggleEvent = (event: EventType, on: boolean) =>
    setEvents((prev) => (on ? [...prev, event] : prev.filter((e) => e !== event)));
  return (
    <Section title={t("title")} description={t("hint")}>
      <form
        onSubmit={submit}
        className="rounded-control border-line bg-surface-2/40 flex flex-col gap-3 border p-3"
      >
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label={t("url")} htmlFor="wh-url" required>
            <Input
              id="wh-url"
              type="url"
              dir="ltr"
              placeholder="https://"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              maxLength={2000}
              required
            />
          </Field>
          <Field label={t("description")} htmlFor="wh-description">
            <Input
              id="wh-description"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              maxLength={500}
            />
          </Field>
        </div>
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-1 text-sm font-medium">{t("eventsLabel")}</legend>
          {EVENT_TYPES.map((event) => {
            const id = `wh-${event}`;
            return (
              <label key={event} htmlFor={id} className="flex items-center gap-2 text-sm">
                <Checkbox
                  id={id}
                  checked={events.includes(event)}
                  onCheckedChange={(on) => toggleEvent(event, on === true)}
                />
                {t(`events.${event.replaceAll(".", "_")}`)}
              </label>
            );
          })}
        </fieldset>
        <div>
          <Button
            type="submit"
            variant="primary"
            disabled={!url.trim() || events.length === 0 || create.isPending}
          >
            <Plus aria-hidden />
            {tc("add")}
          </Button>
        </div>
      </form>
      <p className="text-muted text-xs">{t("verifyHint")}</p>
      {list.isLoading ? <Skeleton className="h-32" /> : null}
      {list.data?.length === 0 ? <EmptyState art="inbox" title={t("empty")} /> : null}
      {list.data?.length ? (
        <ul className="flex flex-col gap-3">
          {list.data.map((e) => (
            <EndpointCard key={e.id} endpoint={e} onSecret={setSecret} />
          ))}
        </ul>
      ) : null}
      <SecretDialog secret={secret} onClose={() => setSecret(null)} />
    </Section>
  );
}
