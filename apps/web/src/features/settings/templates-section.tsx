"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { Dialog, DialogContent, DialogFooter } from "@resana/ui/dialog";
import { EmptyState, Skeleton } from "@resana/ui/feedback";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@resana/ui/select";
import { useQuery } from "@tanstack/react-query";
import { Pencil, Plus, ShieldCheck, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { type FormEvent, useState } from "react";

import { Refine } from "@/components/refine";
import { LintReport } from "@/features/campaigns/preview-panel";
import { api, type Schemas, sendJson } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useAction } from "@/lib/use-api";

import { Section } from "./parts";

type Template = Schemas["TemplateOut"];
const KINDS = ["outreach", "nurture", "re_permission", "network_request"] as const;
const LANGUAGES = ["org", "en", "fa"] as const;

function TemplateDialog({ initial, onClose }: { initial: Template | null; onClose: () => void }) {
  const t = useTranslations("settings.templates");
  const tg = useTranslations("campaigns.goal");
  const tcon = useTranslations("contact.channel");
  const tc = useTranslations("common");
  const [name, setName] = useState(initial?.name ?? "");
  const [kind, setKind] = useState<(typeof KINDS)[number]>(
    (initial?.kind as (typeof KINDS)[number]) ?? "outreach",
  );
  const [channel, setChannel] = useState<"email" | "sms">(
    (initial?.channel as "email" | "sms") ?? "email",
  );
  const [locale, setLocale] = useState<(typeof LANGUAGES)[number]>("org");
  const [subject, setSubject] = useState(initial?.subject ?? "");
  const [body, setBody] = useState(initial?.body ?? "");
  const save = useAction({
    mutationFn: async () => {
      const saved = initial
        ? await sendJson<Template>(
            "PATCH",
            `/v1/templates/${initial.id}`,
            { name: name.trim(), subject: subject.trim() || null, body },
            { "If-Match": `"${initial.version}"` },
          )
        : await sendJson<Template>("POST", "/v1/templates", {
            name: name.trim(),
            kind,
            channel,
            locale: locale === "org" ? null : locale,
            subject: subject.trim() || null,
            body,
          });
      return sendJson<Template>("POST", `/v1/templates/${saved.id}/lint`);
    },
    invalidate: [["templates"]],
    success: tc("saved"),
    onSuccess: onClose,
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (name.trim() && body.trim()) save.mutate(undefined);
  };
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent
        title={initial ? t("edit") : t("new")}
        description={t("dialogHint")}
        side="end"
        closeLabel={tc("close")}
      >
        <form onSubmit={submit} className="flex flex-col gap-4">
          <Field label={t("name")} htmlFor="tp-name" required>
            <Input
              id="tp-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              maxLength={200}
              required
            />
          </Field>
          {!initial ? (
            <div className="grid gap-3 sm:grid-cols-3">
              <Field label={t("kind")} htmlFor="tp-kind">
                <Select value={kind} onValueChange={(v) => setKind(v as typeof kind)}>
                  <SelectTrigger id="tp-kind">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {KINDS.map((k) => (
                      <SelectItem key={k} value={k}>
                        {k === "network_request" ? t("networkRequest") : tg(k)}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </Field>
              <Field label={t("channel")} htmlFor="tp-channel">
                <Select value={channel} onValueChange={(v) => setChannel(v as "email" | "sms")}>
                  <SelectTrigger id="tp-channel">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="email">{tcon("email")}</SelectItem>
                    <SelectItem value="sms">{tcon("sms")}</SelectItem>
                  </SelectContent>
                </Select>
              </Field>
              <Field label={t("language")} htmlFor="tp-locale">
                <Select value={locale} onValueChange={(v) => setLocale(v as typeof locale)}>
                  <SelectTrigger id="tp-locale">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {LANGUAGES.map((value) => (
                      <SelectItem key={value} value={value}>
                        {tc(`languages.${value}`)}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </Field>
            </div>
          ) : null}
          {channel === "email" ? (
            <Field label={t("subject")} htmlFor="tp-subject">
              <Input
                id="tp-subject"
                value={subject}
                onChange={(e) => setSubject(e.target.value)}
                maxLength={300}
              />
            </Field>
          ) : null}
          <Field label={t("body")} htmlFor="tp-body" hint={t("bodyHint")} required>
            <Textarea
              id="tp-body"
              rows={10}
              value={body}
              onChange={(e) => setBody(e.target.value)}
              maxLength={5000}
              dir="auto"
              required
            />
          </Field>
          <Refine
            maxLength={5000}
            surface="message_template"
            field="Outreach message template"
            facts={{ channel }}
            actions={["clearer", "shorten", "friendly", "formal", "fix"]}
            value={body}
            onChange={setBody}
          />
          <DialogFooter>
            <Button type="button" variant="ghost" onClick={onClose}>
              <X aria-hidden />
              {tc("cancel")}
            </Button>
            <Button
              type="submit"
              variant="primary"
              disabled={!name.trim() || !body.trim() || save.isPending}
            >
              <ShieldCheck aria-hidden />
              {t("saveAndCheck")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export function TemplatesSection({ editable }: { editable: boolean }) {
  const t = useTranslations("settings.templates");
  const tg = useTranslations("campaigns.goal");
  const tcon = useTranslations("contact.channel");
  const tc = useTranslations("common");
  const f = useFormat();
  const [editing, setEditing] = useState<Template | null | "new">(null);
  const list = useQuery({
    queryKey: ["templates"],
    queryFn: async () => (await api.GET("/v1/templates")).data ?? [],
  });
  return (
    <Section
      title={t("title")}
      description={t("hint")}
      actions={
        editable ? (
          <Button variant="primary" size="sm" onClick={() => setEditing("new")}>
            <Plus aria-hidden />
            {t("new")}
          </Button>
        ) : null
      }
    >
      {list.isLoading ? <Skeleton className="h-40" /> : null}
      {list.data?.length === 0 ? (
        <EmptyState art="inbox" title={t("empty")} description={t("emptyBody")} />
      ) : null}
      <div className="grid gap-3 xl:grid-cols-2">
        {list.data?.map((tp) => (
          <Card key={tp.id} className="flex flex-col gap-3 p-4">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <p className="font-bold">{tp.name}</p>
                <p className="text-muted text-xs">
                  {tp.kind === "network_request"
                    ? t("networkRequest")
                    : tg.has(tp.kind)
                      ? tg(tp.kind)
                      : tp.kind}{" "}
                  · {tcon.has(tp.channel) ? tcon(tp.channel) : tp.channel} ·{" "}
                  {tc(tp.locale === "fa" ? "languages.fa" : "languages.en")} ·{" "}
                  {f.ago(tp.created_at)}
                </p>
              </div>
              <span className="flex items-center gap-1">
                <Badge
                  tone={
                    tp.lint_status === "passed"
                      ? "success"
                      : tp.lint_status === "failed"
                        ? "danger"
                        : "neutral"
                  }
                >
                  {t(`lint.${tp.lint_status}`)}
                </Badge>
                {editable ? (
                  <Button
                    size="icon-sm"
                    variant="ghost"
                    onClick={() => setEditing(tp)}
                    aria-label={t("editNamed", { name: tp.name })}
                  >
                    <Pencil aria-hidden />
                  </Button>
                ) : null}
              </span>
            </div>
            {tp.subject ? <p className="text-sm font-medium">{tp.subject}</p> : null}
            <p className="text-muted line-clamp-4 text-sm whitespace-pre-line" dir="auto">
              {tp.body}
            </p>
            {tp.lint_report ? <LintReport lint={tp.lint_report} /> : null}
          </Card>
        ))}
      </div>
      {editing ? (
        <TemplateDialog
          initial={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
        />
      ) : null}
    </Section>
  );
}
