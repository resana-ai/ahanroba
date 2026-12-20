"use client";

import { Button } from "@resana/ui/button";
import { ErrorState } from "@resana/ui/feedback";
import { useQueryClient } from "@tanstack/react-query";
import { RotateCcw } from "lucide-react";
import { useTranslations } from "next-intl";

export default function AppError({
  retry,
}: {
  error: Error & { digest?: string };
  retry: () => void;
}) {
  const t = useTranslations("errors");
  const client = useQueryClient();
  function recover() {
    // A malformed successful read can crash the page and remain fresh in
    // React Query. Discard inactive reads before remounting the failed route.
    client.removeQueries({ type: "inactive" });
    retry();
  }
  return (
    <div className="py-16">
      <ErrorState
        title={t("crashTitle")}
        description={t("crashBody")}
        action={
          <Button onClick={recover}>
            <RotateCcw aria-hidden />
            {t("tryAgain")}
          </Button>
        }
      />
    </div>
  );
}
