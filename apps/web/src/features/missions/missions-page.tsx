"use client";

import { Badge } from "@resana/ui/badge";
import { Button, buttonVariants } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { EmptyState, ErrorState, Progress, Skeleton } from "@resana/ui/feedback";
import { Globe2, Plus, RotateCcw, UsersRound } from "lucide-react";
import { useTranslations } from "next-intl";

import { LoadMore } from "@/components/data/load-more";
import { StatusBadge } from "@/components/data/status-badge";
import { PageHeader } from "@/components/page-header";
import { useSession } from "@/components/shell/session-context";
import { Link } from "@/i18n/navigation";
import { getJson, qs, type Schemas } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { type Page, usePaged } from "@/lib/paged";

type Mission = Schemas["MissionOut"];

export function MissionsPage() {
  const t = useTranslations("missions");
  const tc = useTranslations("common");
  const f = useFormat();
  const { atLeast } = useSession();
  const list = usePaged<Mission>(
    ["missions"],
    async (cursor) =>
      (await getJson<Page<Mission>>(`/v1/missions${qs({ cursor, limit: 24 })}`)).data,
  );
  return (
    <>
      <PageHeader
        title={t("title")}
        description={t("description")}
        actions={
          atLeast("recruiter") ? (
            <Link href="/missions/new" className={buttonVariants({ variant: "primary" })}>
              <Plus aria-hidden />
              {t("new")}
            </Link>
          ) : null
        }
      />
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
      {list.isLoading ? (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="rounded-card h-44" />
          ))}
        </div>
      ) : null}
      {!list.isLoading && !list.isError && list.items.length === 0 ? (
        <EmptyState
          art="spark"
          title={t("empty")}
          description={t("emptyBody")}
          action={
            atLeast("recruiter") ? (
              <Link href="/missions/new" className={buttonVariants({ variant: "primary" })}>
                <Plus aria-hidden />
                {t("new")}
              </Link>
            ) : null
          }
        />
      ) : null}
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {list.items.map((m) => {
          const shortlisted = Number(m.progress.shortlisted ?? 0);
          return (
            <Link key={m.id} href={`/missions/${m.id}`} className="group">
              <Card className="group-hover:border-fg/20 flex h-full flex-col gap-3 p-5 transition-colors">
                <div className="flex items-start justify-between gap-2">
                  <h2 className="group-hover:text-accent line-clamp-2 font-bold">{m.title}</h2>
                  <StatusBadge status={m.status} namespace="missions.status" />
                </div>
                <p className="text-muted line-clamp-2 text-sm">{m.brief}</p>
                <div className="flex flex-wrap gap-1.5">
                  {m.sources.map((s) => (
                    <Badge key={s} tone={s === "network" ? "violet" : "sky"}>
                      {s === "network" ? <Globe2 aria-hidden /> : <UsersRound aria-hidden />}
                      {t(`sources.${s}`)}
                    </Badge>
                  ))}
                </div>
                <div className="mt-auto flex flex-col gap-1.5">
                  <Progress
                    value={Math.min(
                      100,
                      Math.round((shortlisted / Math.max(m.target_count, 1)) * 100),
                    )}
                    label={t("shortlistProgress")}
                  />
                  <p className="text-muted flex items-center justify-between text-xs">
                    <span className="num">
                      {t("shortlistOf", { count: shortlisted, target: m.target_count })}
                    </span>
                    <span>{f.ago(m.created_at)}</span>
                  </p>
                </div>
              </Card>
            </Link>
          );
        })}
      </div>
      <LoadMore
        hasNext={Boolean(list.hasNextPage)}
        loading={list.isFetchingNextPage}
        onClick={() => list.fetchNextPage()}
      />
    </>
  );
}
