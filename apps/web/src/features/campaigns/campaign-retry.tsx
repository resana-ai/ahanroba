"use client";

import { Button } from "@resana/ui/button";
import { ErrorState } from "@resana/ui/feedback";
import { RotateCcw } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { ApiError } from "@/lib/api/client";

type Props = { error: unknown; next?: boolean; pending: boolean; retry: () => void };

export function CampaignRetry({ error, next, pending, retry }: Props) {
  const t = useTranslations("campaigns");
  const common = useTranslations("common");
  const limited = error instanceof ApiError && error.status === 429;
  const until = limited ? error.retryAt : undefined;
  const [released, setReleased] = useState<number>();
  const seconds = limited ? error.retrySeconds : undefined;
  useEffect(() => {
    if (!until) return;
    const ms = Math.max(0, until - Date.now());
    const timer = window.setTimeout(() => setReleased(until), ms);
    return () => window.clearTimeout(timer);
  }, [until]);
  const waiting = !!until && released !== until;
  return (
    <ErrorState
      title={limited ? t("limitReached") : next ? t("nextError") : t("loadError")}
      description={waiting && seconds ? t("retryLater", { seconds }) : null}
      action={
        <Button disabled={pending || waiting} onClick={retry}>
          <RotateCcw aria-hidden />
          {next ? t("retryPage") : common("retry")}
        </Button>
      }
    />
  );
}
