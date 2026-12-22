"use client";

import { Button, buttonVariants } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { EmptyState, Skeleton } from "@resana/ui/feedback";
import { Segmented, SegmentedItem } from "@resana/ui/segmented";
import { Undo2, UserRound } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { LoadMore } from "@/components/data/load-more";
import { StatusBadge } from "@/components/data/status-badge";
import { PageHeader } from "@/components/page-header";
import { Link } from "@/i18n/navigation";
import { getJson, qs, type Schemas, sendJson } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { type Page, usePaged } from "@/lib/paged";
import { useAction } from "@/lib/use-api";

type Request = Schemas["ContactRequestOut"];
const STATUSES = ["", "pending", "accepted", "declined", "expired", "withdrawn"] as const;

export function RequestsPage() {
  const t = useTranslations("network");
  const tc = useTranslations("common");
  const f = useFormat();
  const [status, setStatus] = useState<(typeof STATUSES)[number]>("");
  const list = usePaged<Request>(
    ["contact-requests", status],
    async (cursor) =>
      (
        await getJson<Page<Request>>(
          `/v1/network/contact-requests${qs({ status, cursor, limit: 30 })}`,
        )
      ).data,
  );
  const withdraw = useAction({
    mutationFn: (id: string) =>
      sendJson<Request>("POST", `/v1/network/contact-requests/${id}/withdraw`),
    invalidate: [["contact-requests"]],
    success: t("withdrawn"),
  });
  return (
    <>
      <PageHeader title={t("requestsTitle")} description={t("requestsDescription")} />
      <Segmented
        aria-label={t("requestsTitle")}
        value={status || "all"}
        onValueChange={(v) => setStatus(v === "all" ? "" : (v as (typeof STATUSES)[number]))}
        className="mb-4"
      >
        {STATUSES.map((s) => (
          <SegmentedItem key={s || "all"} value={s || "all"}>
            {s ? t(`requestStatus.${s}`) : tc("all")}
          </SegmentedItem>
        ))}
      </Segmented>
      {list.isLoading ? <Skeleton className="rounded-card h-40" /> : null}
      {!list.isLoading && list.items.length === 0 ? (
        <EmptyState
          art="search"
          title={t("noRequests")}
          description={t("noRequestsBody")}
          action={
            <Link href="/search" className={buttonVariants({ variant: "primary" })}>
              {t("findPeople")}
            </Link>
          }
        />
      ) : null}
      <ul className="flex flex-col gap-2">
        {list.items.map((r) => (
          <li key={r.id}>
            <Card className="flex flex-col gap-2 p-4 sm:flex-row sm:items-center">
              <div className="flex min-w-0 flex-1 flex-col gap-1">
                <div className="flex flex-wrap items-center gap-2">
                  <StatusBadge status={r.status} namespace="network.requestStatus" />
                  <span className="text-muted text-xs">{f.ago(r.created_at)}</span>
                  {r.status === "pending" ? (
                    <span className="text-muted text-xs">
                      {t("expiresAt", { date: f.date(r.expires_at) })}
                    </span>
                  ) : null}
                </div>
                <p className="line-clamp-2 text-sm">{r.message}</p>
              </div>
              <div className="flex shrink-0 gap-2">
                {r.talent_id ? (
                  <Link
                    href={`/talent/${r.talent_id}`}
                    className={buttonVariants({ variant: "soft", size: "sm" })}
                  >
                    <UserRound aria-hidden />
                    {t("openRecord")}
                  </Link>
                ) : (
                  <Link
                    href={`/network/${r.resana_profile_id}`}
                    className={buttonVariants({ variant: "outline", size: "sm" })}
                  >
                    {t("open")}
                  </Link>
                )}
                {r.status === "pending" ? (
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => withdraw.mutate(r.id)}
                    disabled={withdraw.isPending}
                  >
                    <Undo2 aria-hidden />
                    {t("withdraw")}
                  </Button>
                ) : null}
              </div>
            </Card>
          </li>
        ))}
      </ul>
      <LoadMore
        hasNext={Boolean(list.hasNextPage)}
        loading={list.isFetchingNextPage}
        onClick={() => list.fetchNextPage()}
      />
    </>
  );
}
