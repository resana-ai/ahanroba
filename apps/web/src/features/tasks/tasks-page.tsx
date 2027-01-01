"use client";

import { Badge } from "@resana/ui/badge";
import { Button, buttonVariants } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { cn } from "@resana/ui/cn";
import { Dialog, DialogContent, DialogFooter } from "@resana/ui/dialog";
import { EmptyState, ErrorState, Skeleton } from "@resana/ui/feedback";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { Segmented, SegmentedItem } from "@resana/ui/segmented";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@resana/ui/select";
import { Checkbox, Switch } from "@resana/ui/toggles";
import {
  CalendarClock,
  CircleCheck,
  Clock,
  Hourglass,
  Megaphone,
  Plus,
  RotateCcw,
  TriangleAlert,
  UserRound,
  X,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { type FormEvent, useState } from "react";

import { DateTimeField } from "@/components/date-field";
import { LoadMore } from "@/components/data/load-more";
import { PageHeader } from "@/components/page-header";
import { useSession } from "@/components/shell/session-context";
import { Link } from "@/i18n/navigation";
import { getJson, qs, type Schemas, sendJson } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useMemberName, useMembers } from "@/lib/members";
import { type Page, usePaged } from "@/lib/paged";
import { tehranInstant } from "@/lib/tehran-time";
import { useAction } from "@/lib/use-api";

type Task = Schemas["TaskOut"];
type View = "open" | "overdue" | "today" | "done";

const KINDS = ["follow_up", "call", "reminder", "send_to_kadr", "review_unknown"] as const;

function NewTaskDialog({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const t = useTranslations("tasks");
  const tc = useTranslations("common");
  const locale = useLocale();
  const { user } = useSession();
  const members = useMembers();
  const [title, setTitle] = useState("");
  const [kind, setKind] = useState<(typeof KINDS)[number]>("follow_up");
  const [due, setDue] = useState("");
  const [assignee, setAssignee] = useState(user.sub);
  const dueAt = tehranInstant(due);
  const valid = !!title.trim() && (!due || !!dueAt);
  const create = useAction({
    mutationFn: () =>
      sendJson<Task>("POST", "/v1/tasks", {
        title: title.trim(),
        kind,
        due_at: dueAt,
        assignee_id: assignee,
      }),
    invalidate: [["tasks"]],
    success: t("created"),
    onSuccess: () => onOpenChange(false),
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (valid && !create.isPending) create.mutate(undefined);
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent title={t("new")} closeLabel={tc("close")}>
        <form onSubmit={submit} className="flex flex-col gap-4">
          <Field label={t("titleLabel")} htmlFor="task-title" required>
            <Input
              id="task-title"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              maxLength={300}
              required
              autoFocus
            />
          </Field>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label={t("kindLabel")} htmlFor="task-kind">
              <Select value={kind} onValueChange={(v) => setKind(v as typeof kind)}>
                <SelectTrigger id="task-kind">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {KINDS.map((k) => (
                    <SelectItem key={k} value={k}>
                      {t(`kind.${k}`)}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Field>
            <Field
              label={t("due")}
              htmlFor="task-due"
              hint={tc("tehranTime")}
              error={due && !dueAt && tc("invalidTime")}
            >
              <DateTimeField id="task-due" value={due} onChange={setDue} />
            </Field>
          </div>
          <Field label={t("assignee")} htmlFor="task-assignee">
            <Select value={assignee} onValueChange={setAssignee}>
              <SelectTrigger id="task-assignee">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {(members.data ?? []).map((m) => (
                  <SelectItem key={m.user_id} value={m.user_id}>
                    {locale === "en" ? m.name_en || m.name : m.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </Field>
          <DialogFooter>
            <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>
              <X aria-hidden />
              {tc("cancel")}
            </Button>
            <Button type="submit" variant="primary" disabled={!valid || create.isPending}>
              <Plus aria-hidden />
              {tc("create")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function TaskRow({ task }: { task: Task }) {
  const t = useTranslations("tasks");
  const f = useFormat();
  const memberName = useMemberName();
  const { user } = useSession();
  const done = task.status === "done";
  const toggle = useAction({
    mutationFn: () =>
      sendJson<Task>("PATCH", `/v1/tasks/${task.id}`, { status: done ? "open" : "done" }),
    invalidate: [["tasks"]],
  });
  const assignee = task.assignee_id === user.sub ? t("me") : memberName(task.assignee_id);
  return (
    <li>
      <Card className={cn("flex items-start gap-3 p-4 transition", done && "opacity-60")}>
        <Checkbox
          className="mt-0.5"
          checked={done}
          disabled={toggle.isPending}
          onCheckedChange={() => toggle.mutate(undefined)}
          aria-label={
            done ? t("reopen", { title: task.title }) : t("complete", { title: task.title })
          }
        />
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <p className={cn("text-sm font-medium", done && "line-through")}>{task.title}</p>
          <p className="text-muted flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
            <Badge
              tone={
                task.kind === "call" ? "success" : task.kind === "send_to_kadr" ? "violet" : "sky"
              }
            >
              {t.has(`kind.${task.kind}`) ? t(`kind.${task.kind}`) : task.kind}
            </Badge>
            {task.talent_id ? (
              <Link
                href={`/talent/${task.talent_id}`}
                className="text-accent inline-flex items-center gap-1 hover:underline"
              >
                <UserRound className="size-3" aria-hidden />
                {task.talent_name ?? t("person")}
              </Link>
            ) : null}
            {task.due_at ? (
              <span
                className={cn(
                  "inline-flex items-center gap-1",
                  task.overdue && !done && "text-danger font-bold",
                )}
              >
                <CalendarClock className="size-3" aria-hidden />
                {task.overdue && !done
                  ? t("overdueSince", { when: f.ago(task.due_at) })
                  : f.date(task.due_at, true)}
              </span>
            ) : null}
            {assignee ? <span>{assignee}</span> : null}
          </p>
        </div>
        {done ? (
          <Button
            size="icon-sm"
            variant="ghost"
            onClick={() => toggle.mutate(undefined)}
            aria-label={t("reopen", { title: task.title })}
          >
            <RotateCcw aria-hidden />
          </Button>
        ) : null}
      </Card>
    </li>
  );
}

export function TasksPage() {
  const t = useTranslations("tasks");
  const tc = useTranslations("common");
  const { user, atLeast } = useSession();
  const [view, setView] = useState<View>("open");
  const [mine, setMine] = useState(true);
  const [creating, setCreating] = useState(false);
  const params = {
    status: view === "done" ? "done" : "open",
    due: view === "overdue" || view === "today" ? view : undefined,
    assignee: mine ? user.sub : undefined,
  };
  const list = usePaged<Task>(
    ["tasks", params],
    async (cursor) =>
      (await getJson<Page<Task>>(`/v1/tasks${qs({ ...params, limit: 50, cursor })}`)).data,
  );
  return (
    <>
      <PageHeader
        title={t("title")}
        description={t("description")}
        actions={
          atLeast("recruiter") ? (
            <Button variant="primary" onClick={() => setCreating(true)}>
              <Plus aria-hidden />
              {t("new")}
            </Button>
          ) : null
        }
      />
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <Segmented
          aria-label={t("title")}
          value={view}
          onValueChange={(v) => setView(v as View)}
          className="max-sm:grid max-sm:w-full max-sm:grid-cols-2 max-sm:[&_button]:h-11 max-sm:[&_button]:justify-center"
        >
          <SegmentedItem value="open">
            <Hourglass aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em]" />
            {t("views.open")}
          </SegmentedItem>
          <SegmentedItem value="overdue">
            <TriangleAlert
              aria-hidden
              className="me-2 inline-block size-4 shrink-0 align-[-0.15em]"
            />
            {t("views.overdue")}
          </SegmentedItem>
          <SegmentedItem value="today">
            <Clock aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em]" />
            {t("views.today")}
          </SegmentedItem>
          <SegmentedItem value="done">
            <CircleCheck
              aria-hidden
              className="me-2 inline-block size-4 shrink-0 align-[-0.15em]"
            />
            {t("views.done")}
          </SegmentedItem>
        </Segmented>
        <label className="flex items-center gap-2 text-sm">
          <Switch checked={mine} onCheckedChange={setMine} />
          {t("onlyMine")}
        </label>
      </div>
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
        <div className="flex flex-col gap-2">
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} className="rounded-card h-20" />
          ))}
        </div>
      ) : null}
      {!list.isLoading && !list.isError && list.items.length === 0 ? (
        <EmptyState
          art="inbox"
          title={view === "done" ? t("emptyDone") : t("empty")}
          description={view === "done" ? undefined : t("emptyBody")}
          action={
            view === "done" ? undefined : (
              <Link href="/campaigns" className={buttonVariants({ variant: "outline" })}>
                <Megaphone aria-hidden />
                {t("emptyAction")}
              </Link>
            )
          }
        />
      ) : null}
      <ul className="flex flex-col gap-2">
        {list.items.map((task) => (
          <TaskRow key={task.id} task={task} />
        ))}
      </ul>
      <LoadMore
        hasNext={Boolean(list.hasNextPage)}
        loading={list.isFetchingNextPage}
        onClick={() => list.fetchNextPage()}
      />
      {creating ? <NewTaskDialog open={creating} onOpenChange={setCreating} /> : null}
    </>
  );
}
