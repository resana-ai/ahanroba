"use client";

import { Button } from "@resana/ui/button";
import { Skeleton } from "@resana/ui/feedback";
import { Textarea } from "@resana/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@resana/ui/select";
import { Table, Td, Th, THead, Tr } from "@resana/ui/table";
import { Checkbox } from "@resana/ui/toggles";
import { Check, ExternalLink } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { Row, Section } from "./parts";
import { type UserSettings, useUserSettings } from "./use-settings";

const CHANNELS = ["in_app"] as const;

function Editor({
  initial,
  coreUrl,
  onSave,
  saving,
}: {
  initial: UserSettings;
  coreUrl: string;
  onSave: (patch: Partial<UserSettings>) => void;
  saving: boolean;
}) {
  const t = useTranslations("settings.personal");
  const tc = useTranslations("common");
  const [draft, setDraft] = useState<UserSettings>(initial);
  const toggle = (event: string, channel: (typeof CHANNELS)[number], on: boolean) => {
    const current = draft.notifications[event] ?? [];
    const next = on ? [...new Set([...current, channel])] : current.filter((c) => c !== channel);
    setDraft({ ...draft, notifications: { ...draft.notifications, [event]: next } });
  };
  const dirty = JSON.stringify(draft) !== JSON.stringify(initial);
  return (
    <div className="flex flex-col gap-5">
      <Section title={t("title")} description={t("hint")}>
        <Row label={t("language")} htmlFor="ps-locale">
          <Select
            value={draft.locale}
            onValueChange={(v) => setDraft({ ...draft, locale: v as UserSettings["locale"] })}
          >
            <SelectTrigger id="ps-locale">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="en">{tc("languages.en")}</SelectItem>
              <SelectItem value="fa">{tc("languages.fa")}</SelectItem>
            </SelectContent>
          </Select>
        </Row>
        <Row label={t("calendar")} htmlFor="ps-calendar">
          <Select
            value={draft.calendar}
            onValueChange={(v) => setDraft({ ...draft, calendar: v as UserSettings["calendar"] })}
          >
            <SelectTrigger id="ps-calendar">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="gregorian">{t("gregorian")}</SelectItem>
              <SelectItem value="jalali">{t("jalali")}</SelectItem>
            </SelectContent>
          </Select>
        </Row>
        <Row label={t("alerts")} hint={t("alertsHint")} htmlFor="ps-alerts">
          <Select
            value={draft.alert_schedule}
            onValueChange={(v) =>
              setDraft({ ...draft, alert_schedule: v as UserSettings["alert_schedule"] })
            }
          >
            <SelectTrigger id="ps-alerts">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="daily">{t("daily")}</SelectItem>
              <SelectItem value="weekly">{t("weekly")}</SelectItem>
            </SelectContent>
          </Select>
        </Row>
        <Row label={t("signature")} hint={t("signatureHint")} htmlFor="ps-signature">
          <Textarea
            id="ps-signature"
            rows={3}
            value={draft.signature ?? ""}
            onChange={(e) => setDraft({ ...draft, signature: e.target.value || null })}
            maxLength={500}
          />
        </Row>
      </Section>
      <Section
        title={t("notifications")}
        description={t("notificationsHint")}
        actions={
          <a
            href={`${coreUrl}/account/notifications`}
            target="_blank"
            rel="noopener noreferrer"
            className="text-accent inline-flex w-fit items-center gap-1 text-sm hover:underline"
          >
            {t("notificationsOpen")}
            <ExternalLink className="size-3.5" aria-hidden />
          </a>
        }
      >
        <div className="rounded-control border-line overflow-x-auto border">
          <Table>
            <THead>
              <tr>
                <Th>{t("event")}</Th>
                {CHANNELS.map((c) => (
                  <Th key={c} className="text-center">
                    {t(`channel.${c}`)}
                  </Th>
                ))}
              </tr>
            </THead>
            <tbody>
              {Object.keys(draft.notifications).map((event) => (
                <Tr key={event}>
                  <Td>{t.has(`events.${event}`) ? t(`events.${event}`) : event}</Td>
                  {CHANNELS.map((c) => (
                    <Td key={c} className="text-center">
                      <Checkbox
                        checked={(draft.notifications[event] ?? []).includes(c)}
                        onCheckedChange={(v) => toggle(event, c, v === true)}
                        aria-label={`${t.has(`events.${event}`) ? t(`events.${event}`) : event} — ${t(`channel.${c}`)}`}
                      />
                    </Td>
                  ))}
                </Tr>
              ))}
            </tbody>
          </Table>
        </div>
      </Section>
      <div className="sticky bottom-4 flex justify-end">
        <Button variant="primary" disabled={!dirty || saving} onClick={() => onSave(draft)}>
          <Check aria-hidden />
          {tc("save")}
        </Button>
      </div>
    </div>
  );
}

export function PersonalSection({ coreUrl }: { coreUrl: string }) {
  const { query, settings, save } = useUserSettings();
  if (query.isLoading || !settings) return <Skeleton className="rounded-card h-96" />;
  return (
    <Editor
      key={query.data?.etag ?? "0"}
      initial={settings}
      coreUrl={coreUrl}
      saving={save.isPending}
      onSave={(p) => save.mutate(p)}
    />
  );
}
