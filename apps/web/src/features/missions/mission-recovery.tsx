import { Button } from "@resana/ui/button";
import { RotateCcw } from "lucide-react";
import { useTranslations } from "next-intl";

export type RecoveryMode = "plan" | "run" | "review";

export function recoveryInterval(mission?: { status: string; retry_mode?: RecoveryMode | null }) {
  if (mission?.status !== "paused") return false;
  return mission.retry_mode === "plan" || mission.retry_mode === "run" ? 60_000 : false;
}

export function MissionRecovery({
  mode,
  reason,
  checking,
  failed,
  onCheck,
}: {
  mode?: RecoveryMode | null;
  reason: string | null;
  checking: boolean;
  failed: boolean;
  onCheck: () => void;
}) {
  const t = useTranslations("missions.recovery");
  let message: "plan" | "run" | "permissions" | "validation" | "review" | "unknown" = "unknown";
  if (mode === "plan" || mode === "run") message = mode;
  if (mode === "review") {
    if (reason === "core_error_403" || reason === "core_error_401") message = "permissions";
    else if (reason === "core_error_422" || reason === "core_error_400") message = "validation";
    else message = "review";
  }
  return (
    <div className="rounded-control border-copper/30 bg-copper/10 flex flex-wrap items-center gap-3 border p-3">
      <div className="min-w-0 flex-1 basis-60 text-sm" role="status">
        <p>{t(message)}</p>
        {failed ? <p className="text-danger mt-1">{t("failed")}</p> : null}
      </div>
      <Button
        type="button"
        variant="outline"
        onClick={onCheck}
        disabled={checking}
        aria-busy={checking}
      >
        <RotateCcw aria-hidden />
        {t("check")}
      </Button>
    </div>
  );
}
