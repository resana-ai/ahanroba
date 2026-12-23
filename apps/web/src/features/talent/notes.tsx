"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Avatar, Skeleton } from "@resana/ui/feedback";
import { Textarea } from "@resana/ui/input";
import { Switch } from "@resana/ui/toggles";
import { useQuery } from "@tanstack/react-query";
import { Check, Lock, NotebookPen, Pencil, Trash2, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { Confirm } from "@/components/data/confirm";
import { useSession } from "@/components/shell/session-context";
import { api, type Schemas, sendJson } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useMemberName } from "@/lib/members";
import { useAction } from "@/lib/use-api";

type Note = Schemas["NoteOut"];

function NoteItem({ note, talentId, mine }: { note: Note; talentId: string; mine: boolean }) {
  const t = useTranslations("talent");
  const tc = useTranslations("common");
  const f = useFormat();
  const memberName = useMemberName();
  const [editing, setEditing] = useState(false);
  const [body, setBody] = useState(note.body);
  const [deleting, setDeleting] = useState(false);
  const author = memberName(note.author_id) ?? t("teammate");
  const save = useAction({
    mutationFn: () => sendJson<Note>("PATCH", `/v1/notes/${note.id}`, { body: body.trim() }),
    invalidate: [
      ["notes", talentId],
      ["timeline", talentId],
    ],
    onSuccess: () => setEditing(false),
  });
  const remove = useAction({
    mutationFn: () => sendJson<void>("DELETE", `/v1/notes/${note.id}`),
    invalidate: [
      ["notes", talentId],
      ["timeline", talentId],
    ],
    onSuccess: () => setDeleting(false),
  });
  return (
    <li className="flex gap-3">
      <Avatar name={author} size={32} />
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <div className="text-muted flex flex-wrap items-center gap-2 text-xs">
          <span className="text-fg font-bold">{author}</span>
          <span>{f.ago(note.created_at)}</span>
          {note.visibility === "private" ? (
            <Badge>
              <Lock aria-hidden />
              {t("privateNote")}
            </Badge>
          ) : null}
          {mine && !editing ? (
            <span className="ms-auto flex gap-1">
              <Button
                size="icon-sm"
                variant="ghost"
                onClick={() => setEditing(true)}
                aria-label={tc("edit")}
              >
                <Pencil aria-hidden />
              </Button>
              <Button
                size="icon-sm"
                variant="ghost"
                onClick={() => setDeleting(true)}
                aria-label={tc("delete")}
              >
                <Trash2 aria-hidden />
              </Button>
            </span>
          ) : null}
        </div>
        {editing ? (
          <div className="flex flex-col gap-2">
            <label htmlFor={`note-${note.id}`} className="sr-only">
              {tc("edit")}
            </label>
            <Textarea
              id={`note-${note.id}`}
              rows={3}
              value={body}
              onChange={(e) => setBody(e.target.value)}
              maxLength={5000}
            />
            <div className="flex justify-end gap-2">
              <Button size="sm" variant="ghost" onClick={() => setEditing(false)}>
                <X aria-hidden />
                {tc("cancel")}
              </Button>
              <Button
                size="sm"
                variant="primary"
                onClick={() => save.mutate(undefined)}
                disabled={!body.trim() || save.isPending}
              >
                <Check aria-hidden />
                {tc("save")}
              </Button>
            </div>
          </div>
        ) : (
          <p className="rounded-control bg-surface-2/60 px-3 py-2 text-sm leading-7 whitespace-pre-line">
            {note.body}
          </p>
        )}
      </div>
      <Confirm
        open={deleting}
        onOpenChange={setDeleting}
        title={t("deleteNote")}
        description={t("deleteNoteBody")}
        confirmLabel={tc("delete")}
        danger
        pending={remove.isPending}
        onConfirm={() => remove.mutate(undefined)}
      />
    </li>
  );
}

export function NotesPanel({ id, canWrite }: { id: string; canWrite: boolean }) {
  const t = useTranslations("talent");
  const { user } = useSession();
  const [body, setBody] = useState("");
  const [priv, setPriv] = useState(false);
  const notes = useQuery({
    queryKey: ["notes", id],
    queryFn: async () =>
      (await api.GET("/v1/talent/{talent_id}/notes", { params: { path: { talent_id: id } } }))
        .data ?? [],
  });
  const add = useAction({
    mutationFn: () =>
      sendJson<Note>("POST", `/v1/talent/${id}/notes`, {
        body: body.trim(),
        visibility: priv ? "private" : "team",
      }),
    invalidate: [
      ["notes", id],
      ["timeline", id],
    ],
    onSuccess: () => {
      setBody("");
      setPriv(false);
    },
  });
  return (
    <div className="flex flex-col gap-5">
      {canWrite ? (
        <form
          className="rounded-card border-line bg-surface focus-within:border-accent flex flex-col gap-2 border p-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (body.trim()) add.mutate(undefined);
          }}
        >
          <label htmlFor="new-note" className="sr-only">
            {t("addNote")}
          </label>
          <Textarea
            id="new-note"
            rows={3}
            value={body}
            onChange={(e) => setBody(e.target.value)}
            placeholder={t("notePlaceholder")}
            maxLength={5000}
            className="border-0 shadow-none focus:ring-0"
          />
          <div className="flex items-center justify-between gap-2">
            <label className="text-muted flex items-center gap-2 text-xs">
              <Switch checked={priv} onCheckedChange={setPriv} />
              {t("privateNote")}
            </label>
            <Button
              type="submit"
              size="sm"
              variant="primary"
              disabled={!body.trim() || add.isPending}
            >
              <NotebookPen aria-hidden />
              {t("addNote")}
            </Button>
          </div>
        </form>
      ) : null}
      {notes.isLoading ? <Skeleton className="h-24" /> : null}
      {notes.data?.length === 0 ? (
        <p className="text-muted py-6 text-center text-sm">{t("noNotes")}</p>
      ) : null}
      <ul className="flex flex-col gap-4">
        {notes.data?.map((n) => (
          <NoteItem key={n.id} note={n} talentId={id} mine={n.author_id === user.sub} />
        ))}
      </ul>
    </div>
  );
}
