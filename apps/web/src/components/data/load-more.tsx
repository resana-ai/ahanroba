"use client";

import { Button } from "@resana/ui/button";
import { useTranslations } from "next-intl";

export function LoadMore({
  hasNext,
  loading,
  onClick,
}: {
  hasNext: boolean;
  loading: boolean;
  onClick: () => void;
}) {
  const t = useTranslations("common");
  if (!hasNext) return null;
  return (
    <div className="flex justify-center py-4">
      <Button variant="outline" className="min-h-11 min-w-32" onClick={onClick} disabled={loading}>
        {loading ? t("loading") : t("loadMore")}
      </Button>
    </div>
  );
}
