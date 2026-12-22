"use client";

import { Badge } from "@resana/ui/badge";
import { useTranslations } from "next-intl";

type Tone = "neutral" | "sky" | "copper" | "violet" | "success" | "danger" | "flow";

const TONES: Record<string, Tone> = {
  draft: "neutral",
  pending_approval: "copper",
  approved: "success",
  scheduled: "sky",
  running: "flow",
  paused: "copper",
  completed: "success",
  cancelled: "neutral",
  failed: "danger",
  uploading: "sky",
  analyzing: "sky",
  mapping: "copper",
  processing: "flow",
  ready_to_commit: "violet",
  committing: "flow",
  committed: "success",
  reverted: "neutral",
  brief_pending: "copper",
  shortlist_ready: "success",
  budget_exhausted: "copper",
  open: "sky",
  done: "success",
  pending: "copper",
  rejected: "danger",
  changes_requested: "copper",
  accepted: "success",
  declined: "danger",
  expired: "neutral",
  withdrawn: "neutral",
  healthy: "success",
  warning: "copper",
  suspended: "danger",
  active: "success",
  archived: "neutral",
  do_not_contact: "danger",
  enrolled: "sky",
  stopped: "neutral",
  replied: "violet",
  bounced: "danger",
};

export function StatusBadge({
  status,
  namespace,
  className,
}: {
  status: string;
  namespace: string;
  className?: string;
}) {
  const t = useTranslations(namespace);
  return (
    <Badge tone={TONES[status] ?? "neutral"} className={className}>
      {t.has(status) ? t(status) : status}
    </Badge>
  );
}
