"use client";

import { Button } from "@resana/ui/button";
import { Dialog, DialogContent, DialogFooter } from "@resana/ui/dialog";
import { Skeleton } from "@resana/ui/feedback";
import { Input } from "@resana/ui/input";
import { RadioCard, RadioGroup } from "@resana/ui/toggles";
import { toast } from "@resana/ui/toast";
import { useInfiniteQuery } from "@tanstack/react-query";
import { BriefcaseBusiness, Plus, Search, Send, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { LoadMore } from "@/components/data/load-more";
import { ApiError, getJson, qs, type Schemas, sendJson } from "@/lib/api/client";
import { useAction } from "@/lib/use-api";

export function KadrDialog({
  talentId,
  open,
  onOpenChange,
}: {
  talentId: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const t = useTranslations("talent");
  const tc = useTranslations("common");
  const [jobId, setJobId] = useState("");
  const [draft, setDraft] = useState("");
  const [q, setQ] = useState("");
  const changed = draft.trim() !== q;
  const jobs = useInfiniteQuery({
    queryKey: ["kadr-jobs", q],
    enabled: open,
    initialPageParam: undefined as string | undefined,
    queryFn: async ({ pageParam }) =>
      (
        await getJson<Schemas["KadrJobList"]>(
          `/v1/kadr/jobs${qs({ q, limit: 20, cursor: pageParam })}`,
        )
      ).data,
    getNextPageParam: (page) => page.next_cursor ?? undefined,
    retry: false,
  });
  const disconnected =
    jobs.error instanceof ApiError &&
    jobs.error.status === 409 &&
    jobs.error.slug === "kadr-not-connected"
      ? jobs.error
      : null;
  const manual = disconnected?.problem.manual_handoff === true;
  const rows = jobs.data?.pages.flatMap((page) => page.items) ?? [];
  const available = !manual && !changed && !jobs.error && rows.some((row) => row.id === jobId);
  const transfer = useAction({
    mutationFn: () =>
      sendJson<Schemas["KadrTransferOut"]>("POST", `/v1/talent/${talentId}/kadr-transfer`, {
        job_id: jobId,
      }),
    invalidate: [["talent", talentId]],
    onSuccess: (out) => {
      toast.success(out.duplicate ? t("kadrAlreadyThere") : t("kadrSent"));
      onOpenChange(false);
    },
  });
  const task = useAction({
    mutationFn: () => sendJson<Schemas["TaskOut"]>("POST", `/v1/talent/${talentId}/send-to-kadr`),
    invalidate: [["tasks"]],
    success: t("kadrQueued"),
    onSuccess: () => onOpenChange(false),
  });
  const reset = () => {
    setJobId("");
    setDraft("");
    setQ("");
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent title={t("sendToKadr")} closeLabel={tc("close")}>
        {disconnected ? (
          <p role="status" className="text-muted text-sm">
            {manual ? t("kadrManual") : t("kadrDisabled")}
          </p>
        ) : (
          <div className="flex min-w-0 flex-col gap-3">
            <form
              role="search"
              aria-label={t("kadrFindJob")}
              className="flex flex-wrap items-end gap-2"
              onSubmit={(event) => {
                event.preventDefault();
                setJobId("");
                setQ(draft.trim());
              }}
            >
              <label className="flex min-w-0 flex-[1_1_10rem] flex-col gap-1 text-sm font-medium">
                {t("kadrFindJob")}
                <Input
                  value={draft}
                  onChange={(event) => {
                    setJobId("");
                    setDraft(event.target.value);
                  }}
                  type="search"
                  maxLength={100}
                  className="h-11"
                  autoComplete="off"
                />
              </label>
              <Button type="submit" variant="outline" className="min-h-11">
                <Search aria-hidden />
                {tc("search")}
              </Button>
              {q || draft ? (
                <Button type="button" variant="ghost" onClick={reset} className="min-h-11">
                  {tc("clear")}
                </Button>
              ) : null}
            </form>
            {changed ? (
              <p role="status" className="text-muted text-sm">
                {t("kadrApplySearch")}
              </p>
            ) : jobs.error ? (
              <div role="alert" className="flex flex-wrap items-center justify-between gap-2">
                <span>{t("kadrLoadFailed")}</span>
                <Button variant="outline" onClick={() => void jobs.refetch()}>
                  {tc("retry")}
                </Button>
              </div>
            ) : jobs.isLoading ? (
              <Skeleton className="h-24" />
            ) : !rows.length ? (
              <p role="status" className="text-muted text-sm">
                {q ? t("kadrNoneMatch") : t("kadrNoJobs")}
              </p>
            ) : (
              <div className="max-h-[44dvh] overflow-y-auto p-1">
                <RadioGroup value={jobId} onValueChange={setJobId} aria-label={t("kadrPickJob")}>
                  {rows.map((job) => (
                    <RadioCard key={job.id} value={job.id}>
                      <span className="flex min-w-0 items-center gap-2 font-medium [overflow-wrap:anywhere]">
                        <BriefcaseBusiness aria-hidden className="size-4 shrink-0" />
                        {job.title}
                      </span>
                      {job.city || job.status === "paused" ? (
                        <span className="text-muted text-xs">
                          {[job.city, job.status === "paused" ? t("kadrPaused") : null]
                            .filter(Boolean)
                            .join(" · ")}
                        </span>
                      ) : null}
                    </RadioCard>
                  ))}
                </RadioGroup>
                <LoadMore
                  hasNext={jobs.hasNextPage}
                  loading={jobs.isFetchingNextPage}
                  onClick={() => void jobs.fetchNextPage()}
                />
              </div>
            )}
          </div>
        )}
        <DialogFooter>
          <Button variant="ghost" onClick={() => onOpenChange(false)}>
            <X aria-hidden /> {tc("cancel")}
          </Button>
          {manual ? (
            <Button
              variant="primary"
              disabled={task.isPending}
              onClick={() => task.mutate(undefined)}
            >
              <Plus aria-hidden />
              {t("kadrCreateTask")}
            </Button>
          ) : !disconnected ? (
            <Button
              variant="primary"
              disabled={!available || transfer.isPending || jobs.isFetching}
              onClick={() => transfer.mutate(undefined)}
            >
              <Send aria-hidden /> {t("kadrSend")}
            </Button>
          ) : null}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
