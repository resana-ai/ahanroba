"use client";

import { Badge } from "@resana/ui/badge";
import { cn } from "@resana/ui/cn";
import { Tooltip } from "@resana/ui/tooltip";
import {
  AlertTriangle,
  Ban,
  CheckCircle2,
  FileText,
  Mail,
  MessageSquare,
  RefreshCcw,
  Send,
  UserRoundCheck,
} from "lucide-react";
import { useTranslations } from "next-intl";

type Tone = "success" | "sky" | "copper" | "danger" | "neutral";

const STATE_TONE: Record<string, Tone> = {
  allowed: "success",
  one_to_one_only: "sky",
  re_permission_only: "copper",
  blocked: "danger",
};

const STATE_ICON = {
  allowed: CheckCircle2,
  one_to_one_only: UserRoundCheck,
  re_permission_only: RefreshCcw,
  blocked: Ban,
} as const;

const CHANNEL_ICON = { email: Mail, sms: MessageSquare, request: Send } as const;

export function ContactState({
  state,
  reason,
  channel,
}: {
  state: string;
  reason?: string | null;
  channel?: string;
}) {
  const t = useTranslations("contact");
  const Icon = STATE_ICON[state as keyof typeof STATE_ICON] ?? Ban;
  const ChannelIcon = channel ? CHANNEL_ICON[channel as keyof typeof CHANNEL_ICON] : null;
  const label = t.has(`state.${state}`) ? t(`state.${state}`) : state;
  const badge = (
    <Badge tone={STATE_TONE[state] ?? "neutral"} className="cursor-default">
      {ChannelIcon ? <ChannelIcon aria-hidden /> : <Icon aria-hidden />}
      {channel ? <span className="sr-only">{t(`channel.${channel}`)}: </span> : null}
      {label}
    </Badge>
  );
  if (!reason) return badge;
  return (
    <Tooltip content={t.has(`reason.${reason}`) ? t(`reason.${reason}`) : reason}>{badge}</Tooltip>
  );
}

export function ContactStrip({
  states,
  reasons,
  compact,
}: {
  states: Record<string, string>;
  reasons?: Record<string, string>;
  compact?: boolean;
}) {
  const t = useTranslations("contact");
  const entries = Object.entries(states);
  if (!entries.length) return <ContactState state="blocked" reason="no_contact_point" />;
  if (compact) {
    return (
      <span className="inline-flex items-center gap-1.5">
        {entries.map(([channel, state]) => {
          const Icon = CHANNEL_ICON[channel as keyof typeof CHANNEL_ICON] ?? Mail;
          const reason = reasons?.[channel];
          const tone = STATE_TONE[state] ?? "neutral";
          return (
            <Tooltip
              key={channel}
              content={`${t(`channel.${channel}`)}: ${t(`state.${state}`)}${reason && t.has(`reason.${reason}`) ? ` — ${t(`reason.${reason}`)}` : ""}`}
            >
              <span
                className={cn(
                  "inline-flex size-7 items-center justify-center rounded-full border",
                  tone === "success" &&
                    "border-success/30 bg-success/10 text-success-700 dark:text-success-300",
                  tone === "sky" && "border-sky/30 bg-sky/10 dark:text-sky text-sky-700",
                  tone === "copper" &&
                    "border-copper/40 bg-copper/10 text-copper-700 dark:text-copper",
                  tone === "danger" && "border-red-copper/30 bg-red-copper/10 text-danger",
                )}
                aria-label={`${t(`channel.${channel}`)}: ${t(`state.${state}`)}`}
                role="img"
              >
                <Icon className="size-3.5" aria-hidden />
              </span>
            </Tooltip>
          );
        })}
      </span>
    );
  }
  return (
    <span className="flex flex-wrap gap-1.5">
      {entries.map(([channel, state]) => (
        <ContactState key={channel} channel={channel} state={state} reason={reasons?.[channel]} />
      ))}
    </span>
  );
}

export function Freshness({ age, warning }: { age?: string | null; warning?: string | null }) {
  const t = useTranslations("talent");
  if (!age) return null;
  return (
    <Tooltip content={warning ?? t("cv", { year: age })}>
      <Badge tone={warning ? "copper" : "neutral"} className="cursor-default">
        {warning ? <AlertTriangle aria-hidden /> : <FileText aria-hidden />}
        {t("cv", { year: age })}
      </Badge>
    </Tooltip>
  );
}

export function SourceBadges({ sources }: { sources: string[] }) {
  const t = useTranslations("source");
  return (
    <span className="flex flex-wrap gap-1">
      {sources.map((s) => (
        <Badge key={s} tone="violet">
          {t.has(s) ? t(s) : s}
        </Badge>
      ))}
    </span>
  );
}
