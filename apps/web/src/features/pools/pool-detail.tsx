"use client";

import { Badge } from "@resana/ui/badge";
import { Button, buttonVariants } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { EmptyState, ErrorState, Skeleton } from "@resana/ui/feedback";
import { Menu, MenuContent, MenuItem, MenuSeparator, MenuTrigger } from "@resana/ui/menu";
import { Segmented, SegmentedItem } from "@resana/ui/segmented";
import { Table, Td, Th, THead, Tr } from "@resana/ui/table";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  Bot,
  Download,
  List,
  Lock,
  Megaphone,
  MoreHorizontal,
  Pencil,
  RotateCcw,
  Search,
  SquareKanban,
  Trash2,
  UserMinus,
  UsersRound,
} from "lucide-react";
import { useTranslations } from "next-intl";
import { useRef, useState } from "react";

import { Confirm } from "@/components/data/confirm";
import { ExportDialog } from "@/components/data/export-dialog";
import { LoadMore } from "@/components/data/load-more";
import { useSession } from "@/components/shell/session-context";
import { ContactStrip, Freshness } from "@/components/talent/badges";
import { Link, useRouter } from "@/i18n/navigation";
import { ApiError, getJson, qs, type Schemas, sendJson } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useMemberName } from "@/lib/members";
import { type Page, usePaged } from "@/lib/paged";
import { useAction } from "@/lib/use-api";

import { type Member, MemberCell } from "./member-cell";
import { type PoolDraft, PoolForm } from "./pool-form";
import {
  type Stage,
  StageBadge,
  StageBoard,
  type StageCounts,
  StageFilter,
  StageHint,
  StageSelect,
} from "./stages";

type Pool = Schemas["PoolOut"];

export function PoolDetail({ id }: { id: string }) {
  const t = useTranslations("pools");
  const tc = useTranslations("common");
  const f = useFormat();
  const router = useRouter();
  const memberName = useMemberName();
  const { atLeast, isAdmin } = useSession();
  const canWrite = atLeast("recruiter");
  const actions = useRef<HTMLButtonElement>(null);
  const [dialog, setDialog] = useState<null | "edit" | "delete" | "export">(null);
  const [removing, setRemoving] = useState<Member | null>(null);
  const [view, setView] = useState<"list" | "board">("list");
  const [stage, setStage] = useState<Stage | "all">("all");
  const pool = useQuery({
    queryKey: ["pool", id],
    queryFn: () => getJson<Pool>(`/v1/pools/${id}`),
    retry: false,
  });
  const members = usePaged<Member>(
    ["pool", id, "members", "list", stage],
    async (cursor) =>
      (
        await getJson<Page<Member>>(
          `/v1/pools/${id}/members${qs({ limit: 50, cursor, stage: stage === "all" ? undefined : stage })}`,
        )
      ).data,
    view === "list",
  );
  const move = useAction({
    mutationFn: ({ refs, to }: { refs: string[]; to: Stage }) =>
      sendJson<Schemas["StageMoved"]>("POST", `/v1/pools/${id}/members/stage`, {
        talent_refs: refs,
        stage: to,
      }),
    invalidate: [["pool", id]],
    success: t("moved"),
  });
  const onMove = (refs: string[], to: Stage) => move.mutate({ refs, to });
  const edit = useAction({
    mutationFn: (draft: PoolDraft) =>
      sendJson<Pool>(
        "PATCH",
        `/v1/pools/${id}`,
        draft,
        pool.data?.etag ? { "If-Match": pool.data.etag } : undefined,
      ),
    invalidate: [["pool", id], ["pools"]],
    success: tc("saved"),
    onSuccess: () => setDialog(null),
  });
  const remove = useAction({
    mutationFn: () => sendJson<void>("DELETE", `/v1/pools/${id}`),
    invalidate: [["pools"]],
    success: t("deleted"),
    onSuccess: () => router.push("/pools"),
  });
  const removeMember = useAction({
    mutationFn: (ref: string) =>
      sendJson<void>("DELETE", `/v1/pools/${id}/members/${encodeURIComponent(ref)}`),
    invalidate: [["pool", id], ["pools"]],
    success: t("removed"),
    onSuccess: () => setRemoving(null),
  });
  if (pool.isLoading) return <Skeleton className="rounded-card h-96" />;
  if (pool.error instanceof ApiError && pool.error.status === 404) {
    return (
      <EmptyState
        art="people"
        title={t("notFound")}
        action={
          <Link href="/pools" className={buttonVariants({ variant: "outline" })}>
            {t("backToPools")}
          </Link>
        }
      />
    );
  }
  if (!pool.data)
    return (
      <ErrorState
        title={t("loadError")}
        action={
          <Button onClick={() => pool.refetch()}>
            <RotateCcw aria-hidden />
            {tc("retry")}
          </Button>
        }
      />
    );
  const p = pool.data.data;
  const counts: StageCounts = p.stage_counts;
  return (
    <div className="flex flex-col gap-5">
      <Link
        href="/pools"
        className="text-muted hover:text-fg inline-flex w-fit items-center gap-1 text-sm"
      >
        <ArrowRight className="size-4 ltr:rotate-180" aria-hidden />
        {t("backToPools")}
      </Link>
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div className="flex min-w-0 flex-col gap-1.5">
          <div className="flex flex-wrap items-center gap-2">
            {p.mission_id ? (
              <Link href={`/missions/${p.mission_id}`}>
                <Badge tone="violet">
                  <Bot aria-hidden />
                  {t("fromMission")}
                </Badge>
              </Link>
            ) : null}
            <Badge>
              {p.visibility === "private" ? <Lock aria-hidden /> : <UsersRound aria-hidden />}
              {p.visibility === "private" ? t("private") : t("team")}
            </Badge>
            {p.shared_with_hiring_managers ? <Badge tone="sky">{t("sharedHm")}</Badge> : null}
          </div>
          <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">{p.name}</h1>
          {p.description ? <p className="text-muted max-w-2xl text-sm">{p.description}</p> : null}
          <p className="text-muted text-xs">
            {t("members", { count: p.member_count })} ·{" "}
            {t("ownerBy", { name: memberName(p.owner_id) ?? tc("unknown") })} ·{" "}
            {f.ago(p.created_at)}
          </p>
        </div>
        {canWrite ? (
          <div className="flex flex-wrap items-center gap-2">
            <Link
              href={`/campaigns/new?pool=${id}`}
              className={buttonVariants({ variant: "primary" })}
            >
              <Megaphone aria-hidden />
              {t("campaign")}
            </Link>
            <Link href="/search" className={buttonVariants({ variant: "outline" })}>
              <Search aria-hidden />
              {t("findMore")}
            </Link>
            <Menu>
              <MenuTrigger asChild>
                <Button ref={actions} variant="ghost" size="icon" aria-label={tc("actions")}>
                  <MoreHorizontal aria-hidden />
                </Button>
              </MenuTrigger>
              <MenuContent>
                <MenuItem onSelect={() => setDialog("edit")}>
                  <Pencil aria-hidden />
                  {t("edit")}
                </MenuItem>
                {isAdmin ? (
                  <MenuItem onSelect={() => setDialog("export")}>
                    <Download aria-hidden />
                    {t("export")}
                  </MenuItem>
                ) : null}
                <MenuSeparator />
                <MenuItem onSelect={() => setDialog("delete")} className="text-danger">
                  <Trash2 aria-hidden />
                  {t("delete")}
                </MenuItem>
              </MenuContent>
            </Menu>
          </div>
        ) : null}
      </div>
      {p.member_count > 0 ? (
        <div className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-muted max-w-2xl text-xs">{t("stageHelp")}</p>
            <Segmented
              value={view}
              onValueChange={(next) => setView(next as "list" | "board")}
              aria-label={t("view")}
            >
              <SegmentedItem value="list">
                <List aria-hidden />
                {t("viewList")}
              </SegmentedItem>
              <SegmentedItem value="board">
                <SquareKanban aria-hidden />
                {t("viewBoard")}
              </SegmentedItem>
            </Segmented>
          </div>
          {view === "list" ? (
            <StageFilter counts={counts} total={p.member_count} value={stage} onChange={setStage} />
          ) : null}
        </div>
      ) : null}
      {view === "board" && p.member_count > 0 ? (
        <StageBoard
          poolId={id}
          counts={counts}
          canWrite={canWrite}
          pending={move.isPending}
          onMove={onMove}
        />
      ) : null}
      {view === "list" && members.isLoading ? <Skeleton className="rounded-card h-64" /> : null}
      {view === "list" && !members.isLoading && members.items.length === 0 && stage !== "all" ? (
        <p className="text-muted py-6 text-center text-sm">{t("emptyStage")}</p>
      ) : null}
      {p.member_count === 0 && !members.isLoading && members.items.length === 0 ? (
        <EmptyState
          art="people"
          title={t("emptyMembers")}
          description={t("emptyMembersBody")}
          action={
            <Link href="/search" className={buttonVariants({ variant: "primary" })}>
              <Search aria-hidden />
              {t("findMore")}
            </Link>
          }
        />
      ) : null}
      {view === "list" && members.items.length ? (
        <ul className="flex flex-col gap-2 md:hidden">
          {members.items.map((m) => (
            <li key={m.talent_ref}>
              <Card className="flex flex-col gap-3 p-4">
                <div className="flex items-start justify-between gap-2">
                  <MemberCell member={m} />
                  {canWrite ? (
                    <Button
                      size="icon-sm"
                      variant="ghost"
                      onClick={() => setRemoving(m)}
                      aria-label={t("remove")}
                    >
                      <UserMinus aria-hidden />
                    </Button>
                  ) : null}
                </div>
                {m.note ? <p className="text-muted text-xs">{m.note}</p> : null}
                <div className="flex flex-col gap-1">
                  {canWrite ? (
                    <StageSelect
                      value={m.stage}
                      disabled={move.isPending}
                      label={t("moveTo")}
                      onChange={(next) => onMove([m.talent_ref], next)}
                    />
                  ) : (
                    <StageBadge stage={m.stage} />
                  )}
                  <StageHint member={m} />
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone={m.source === "network" ? "violet" : "neutral"}>
                    {m.source === "network" ? t("networkMember") : t("ownMember")}
                  </Badge>
                  {m.talent ? (
                    <ContactStrip
                      states={m.talent.contactability}
                      reasons={m.talent.contactability_reasons}
                      compact
                    />
                  ) : (
                    <span className="text-muted text-xs">{t("viaRequest")}</span>
                  )}
                  <span className="text-muted ms-auto text-xs">{f.ago(m.added_at)}</span>
                </div>
              </Card>
            </li>
          ))}
        </ul>
      ) : null}
      {view === "list" && members.items.length ? (
        <Card className="hidden overflow-x-auto p-0 md:block">
          <Table>
            <THead>
              <tr>
                <Th>{t("person")}</Th>
                <Th>{t("stage")}</Th>
                <Th>{t("source")}</Th>
                <Th>{t("contactability")}</Th>
                <Th>{t("addedAt")}</Th>
                {canWrite ? <Th className="w-12">{tc("actions")}</Th> : null}
              </tr>
            </THead>
            <tbody>
              {members.items.map((m) => (
                <Tr key={m.talent_ref}>
                  <Td className="max-w-80">
                    <MemberCell member={m} />
                    {m.note ? <p className="text-muted mt-1 ps-12 text-xs">{m.note}</p> : null}
                  </Td>
                  <Td>
                    <div className="flex flex-col gap-1">
                      {canWrite ? (
                        <StageSelect
                          value={m.stage}
                          disabled={move.isPending}
                          label={t("moveTo")}
                          onChange={(next) => onMove([m.talent_ref], next)}
                        />
                      ) : (
                        <StageBadge stage={m.stage} />
                      )}
                      <StageHint member={m} />
                    </div>
                  </Td>
                  <Td>
                    <Badge tone={m.source === "network" ? "violet" : "neutral"}>
                      {m.source === "network" ? t("networkMember") : t("ownMember")}
                    </Badge>
                  </Td>
                  <Td>
                    {m.talent ? (
                      <span className="flex items-center gap-1.5">
                        <ContactStrip
                          states={m.talent.contactability}
                          reasons={m.talent.contactability_reasons}
                          compact
                        />
                        <Freshness age={m.talent.resume_age} warning={m.talent.freshness_warning} />
                      </span>
                    ) : (
                      <span className="text-muted text-xs">{t("viaRequest")}</span>
                    )}
                  </Td>
                  <Td className="text-muted text-xs whitespace-nowrap">{f.ago(m.added_at)}</Td>
                  {canWrite ? (
                    <Td>
                      <Button
                        size="icon-sm"
                        variant="ghost"
                        onClick={() => setRemoving(m)}
                        aria-label={t("remove")}
                      >
                        <UserMinus aria-hidden />
                      </Button>
                    </Td>
                  ) : null}
                </Tr>
              ))}
            </tbody>
          </Table>
        </Card>
      ) : null}
      <LoadMore
        hasNext={view === "list" && Boolean(members.hasNextPage)}
        loading={members.isFetchingNextPage}
        onClick={() => members.fetchNextPage()}
      />
      {dialog === "edit" ? (
        <PoolForm
          open
          onOpenChange={() => setDialog(null)}
          returnFocus={actions}
          initial={p}
          title={t("edit")}
          pending={edit.isPending}
          onSubmit={(d) => edit.mutate(d)}
        />
      ) : null}
      {dialog === "export" ? (
        <ExportDialog open onOpenChange={() => setDialog(null)} target={{ pool_id: id }} />
      ) : null}
      <Confirm
        open={dialog === "delete"}
        onOpenChange={() => setDialog(null)}
        title={t("delete")}
        description={t("deleteConfirm")}
        confirmLabel={tc("delete")}
        danger
        pending={remove.isPending}
        onConfirm={() => remove.mutate(undefined)}
      />
      <Confirm
        open={Boolean(removing)}
        onOpenChange={(open) => !open && setRemoving(null)}
        title={t("remove")}
        description={t("removeConfirm")}
        confirmLabel={tc("remove")}
        pending={removeMember.isPending}
        onConfirm={() => removing && removeMember.mutate(removing.talent_ref)}
      />
    </div>
  );
}
