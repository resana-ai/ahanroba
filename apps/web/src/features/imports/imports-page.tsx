"use client";

import { Button, buttonVariants } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { EmptyState, ErrorState, Progress, Skeleton } from "@resana/ui/feedback";
import { FileArchive, Plus, RotateCcw } from "lucide-react";
import { useTranslations } from "next-intl";

import { LoadMore } from "@/components/data/load-more";
import { StatusBadge } from "@/components/data/status-badge";
import { PageHeader } from "@/components/page-header";
import { useSession } from "@/components/shell/session-context";
import { Link } from "@/i18n/navigation";
import { getJson, qs, type Schemas } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useMemberName } from "@/lib/members";
import { type Page, usePaged } from "@/lib/paged";

import { stageFraction } from "./progress";

type Batch = Schemas["ImportOut"];

export function ImportsPage() {
  const t = useTranslations("imports");
  const tc = useTranslations("common");
  const tsrc = useTranslations("source");
  const f = useFormat();
  const memberName = useMemberName();
  const { atLeast } = useSession();
  const list = usePaged<Batch>(
    ["imports"],
    async (cursor) => (await getJson<Page<Batch>>(`/v1/imports${qs({ cursor, limit: 20 })}`)).data,
  );
  const busy = list.items.some((b) => ["uploading", "processing", "committing"].includes(b.status));
  return (
    <>
      <PageHeader
        title={t("title")}
        description={t("description")}
        actions={
          atLeast("recruiter") ? (
            <Link href="/imports/new" className={buttonVariants({ variant: "primary" })}>
              <Plus aria-hidden />
              {t("new")}
            </Link>
          ) : null
        }
      />
      {busy ? <p className="text-muted mb-3 text-xs">{t("liveHint")}</p> : null}
      {list.isError ? (
        <ErrorState
          title={t("loadError")}
          action={
            <Button onClick={() => list.refetch()}>
              <RotateCcw aria-hidden />
              {tc("retry")}
            </Button>
          }
        />
      ) : null}
      {list.isLoading ? <Skeleton className="rounded-card h-48" /> : null}
      {!list.isLoading && !list.isError && list.items.length === 0 ? (
        <EmptyState
          art="document"
          title={t("empty")}
          description={t("emptyBody")}
          action={
            atLeast("recruiter") ? (
              <Link href="/imports/new" className={buttonVariants({ variant: "primary" })}>
                <Plus aria-hidden />
                {t("new")}
              </Link>
            ) : null
          }
        />
      ) : null}
      <ul className="flex flex-col gap-2">
        {list.items.map((b) => {
          const fraction = stageFraction(b.status, b.progress);
          return (
            <li key={b.id}>
              <Link href={`/imports/${b.id}`} className="group block">
                <Card className="group-hover:border-fg/20 flex flex-col gap-3 p-4 transition sm:flex-row sm:items-center">
                  <span className="bg-accent-soft text-accent flex size-11 shrink-0 items-center justify-center rounded-xl">
                    <FileArchive className="size-5" aria-hidden />
                  </span>
                  <div className="flex min-w-0 flex-1 flex-col gap-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="group-hover:text-accent truncate font-bold">
                        {b.name || t("untitled")}
                      </p>
                      <StatusBadge status={b.status} namespace="imports.status" />
                    </div>
                    <p className="text-muted text-xs">
                      {tsrc.has(b.source_type) ? tsrc(b.source_type) : b.source_type} ·{" "}
                      {t("filesCount", { count: b.files.length })} ·{" "}
                      {memberName(b.created_by) ?? ""} · {f.ago(b.created_at)}
                    </p>
                    {fraction !== null ? (
                      <Progress
                        value={Math.round(fraction * 100)}
                        label={t(`stage.${b.status}`)}
                        className="mt-1 max-w-md"
                      />
                    ) : null}
                  </div>
                  <div className="flex shrink-0 gap-4 text-center">
                    {b.status === "committed" ? (
                      <>
                        <div>
                          <p className="num text-lg font-bold">{f.n(b.stats.created ?? 0)}</p>
                          <p className="text-muted text-xs">{t("stats.created")}</p>
                        </div>
                        <div>
                          <p className="num text-lg font-bold">{f.n(b.stats.merged ?? 0)}</p>
                          <p className="text-muted text-xs">{t("stats.merged")}</p>
                        </div>
                      </>
                    ) : b.stats.rows_total ? (
                      <div>
                        <p className="num text-lg font-bold">{f.n(b.stats.rows_total)}</p>
                        <p className="text-muted text-xs">{t("stats.rows_total")}</p>
                      </div>
                    ) : null}
                  </div>
                </Card>
              </Link>
            </li>
          );
        })}
      </ul>
      <LoadMore
        hasNext={Boolean(list.hasNextPage)}
        loading={list.isFetchingNextPage}
        onClick={() => list.fetchNextPage()}
      />
    </>
  );
}
