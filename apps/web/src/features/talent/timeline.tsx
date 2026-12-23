"use client";

import { cn } from "@resana/ui/cn";
import { Skeleton } from "@resana/ui/feedback";
import {
  Ban,
  CalendarCheck,
  CircleDot,
  Eye,
  FileInput,
  GitMerge,
  Kanban,
  type LucideIcon,
  MailCheck,
  MessageCircleReply,
  NotebookPen,
  PhoneCall,
  Send,
  ShieldCheck,
  Tag,
  UserPlus,
  UsersRound,
} from "lucide-react";
import { useTranslations } from "next-intl";

import { LoadMore } from "@/components/data/load-more";
import { getJson, qs, type Schemas } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useMemberName } from "@/lib/members";
import { type Page, usePaged } from "@/lib/paged";

type Event = Schemas["TimelineOut"];

const ICONS: Record<string, LucideIcon> = {
  imported: FileInput,
  created: UserPlus,
  merged: GitMerge,
  unmerged: GitMerge,
  note: NotebookPen,
  call: PhoneCall,
  meeting: CalendarCheck,
  message_sent: Send,
  reply: MessageCircleReply,
  unsubscribed: Ban,
  pool_added: UsersRound,
  pool_removed: UsersRound,
  pool_stage: Kanban,
  tag_added: Tag,
  contact_request: MailCheck,
  re_permission: ShieldCheck,
  contacts_revealed: Eye,
};

const ACCENT: Record<string, string> = {
  reply: "bg-violet/15 text-violet-700 dark:text-violet-300",
  message_sent: "bg-sky/15 text-sky-700 dark:text-sky",
  unsubscribed: "bg-red-copper/15 text-danger",
  call: "bg-success/15 text-success-700 dark:text-success-300",
  meeting: "bg-success/15 text-success-700 dark:text-success-300",
  re_permission: "bg-success/15 text-success-700 dark:text-success-300",
  pool_stage: "bg-violet/15 text-violet-700 dark:text-violet-300",
};

export function TimelinePanel({ id }: { id: string }) {
  const t = useTranslations("timeline");
  const tt = useTranslations("talent");
  const f = useFormat();
  const memberName = useMemberName();
  const list = usePaged<Event>(
    ["timeline", id],
    async (cursor) =>
      (await getJson<Page<Event>>(`/v1/talent/${id}/timeline${qs({ limit: 30, cursor })}`)).data,
  );
  if (list.isLoading) return <Skeleton className="h-64" />;
  if (!list.items.length)
    return <p className="text-muted py-8 text-center text-sm">{tt("noTimeline")}</p>;
  return (
    <>
      <ol className="border-line relative flex flex-col gap-5 border-s ps-6">
        {list.items.map((e) => {
          const Icon = ICONS[e.kind] ?? CircleDot;
          const actor = memberName(e.actor_id);
          return (
            <li key={e.id} className="relative">
              <span
                className={cn(
                  "border-surface bg-surface-2 text-muted absolute -start-[2.3rem] top-0 flex size-7 items-center justify-center rounded-full border-4",
                  ACCENT[e.kind],
                )}
              >
                <Icon className="size-3.5" aria-hidden />
              </span>
              <p className="text-sm font-medium">{t.has(e.kind) ? t(e.kind) : e.kind}</p>
              {e.summary ? (
                <p className="text-muted mt-0.5 text-sm text-pretty whitespace-pre-line">
                  {e.summary}
                </p>
              ) : null}
              <p className="text-muted mt-1 text-xs">
                <time dateTime={e.at}>{f.date(e.at, true)}</time>
                {actor ? <span> · {actor}</span> : null}
              </p>
            </li>
          );
        })}
      </ol>
      <LoadMore
        hasNext={Boolean(list.hasNextPage)}
        loading={list.isFetchingNextPage}
        onClick={() => list.fetchNextPage()}
      />
    </>
  );
}
