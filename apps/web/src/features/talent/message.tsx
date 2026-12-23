"use client";

import { Button } from "@resana/ui/button";
import { Dialog, DialogContent, DialogFooter } from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { RadioCard, RadioGroup } from "@resana/ui/toggles";
import { Mail, MessageSquare, Send, ShieldCheck, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { type FormEvent, useState } from "react";

import { Refine } from "@/components/refine";
import { type Schemas, sendJson } from "@/lib/api/client";
import { useAction } from "@/lib/use-api";

type Talent = Schemas["TalentOut"];

export function MessageDialog({
  id,
  talent,
  open,
  onOpenChange,
}: {
  id: string;
  talent: Talent;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const t = useTranslations("talent");
  const tcon = useTranslations("contact");
  const tc = useTranslations("common");
  const channels = talent.contactability_detail
    .filter(
      (c) =>
        (c.channel === "email" || c.channel === "sms") &&
        (c.state === "allowed" || c.state === "one_to_one_only"),
    )
    .map((c) => c.channel as "email" | "sms");
  const [channel, setChannel] = useState<"email" | "sms">(channels[0] ?? "email");
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const send = useAction({
    mutationFn: () =>
      sendJson<Schemas["DirectMessageOut"]>("POST", `/v1/talent/${id}/messages`, {
        channel,
        subject: channel === "email" ? subject.trim() || null : null,
        body: body.trim(),
      }),
    invalidate: [
      ["timeline", id],
      ["talent", id],
    ],
    success: t("messageSent"),
    onSuccess: () => onOpenChange(false),
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (body.trim()) send.mutate(undefined);
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        title={t("sendMessage")}
        description={t("messageHint")}
        closeLabel={tc("close")}
      >
        <form onSubmit={submit} className="flex flex-col gap-4">
          {channels.length > 1 ? (
            <fieldset>
              <legend className="mb-1.5 text-sm font-medium">{t("channel")}</legend>
              <RadioGroup
                value={channel}
                onValueChange={(v) => setChannel(v as "email" | "sms")}
                className="grid grid-cols-2 gap-2"
              >
                {channels.map((c) => (
                  <RadioCard key={c} value={c} className="flex-row items-center gap-2">
                    {c === "email" ? (
                      <Mail className="text-accent size-4" aria-hidden />
                    ) : (
                      <MessageSquare className="text-accent size-4" aria-hidden />
                    )}
                    <span className="text-sm font-medium">{tcon(`channel.${c}`)}</span>
                  </RadioCard>
                ))}
              </RadioGroup>
            </fieldset>
          ) : null}
          {channel === "email" ? (
            <Field label={t("subject")} htmlFor="dm-subject">
              <Input
                id="dm-subject"
                value={subject}
                onChange={(e) => setSubject(e.target.value)}
                maxLength={300}
              />
            </Field>
          ) : null}
          <Field label={t("body")} htmlFor="dm-body" required>
            <Textarea
              id="dm-body"
              rows={7}
              value={body}
              onChange={(e) => setBody(e.target.value)}
              maxLength={5000}
              required
            />
          </Field>
          <Refine
            maxLength={5000}
            surface="message"
            field="Message from a recruiter to one person"
            facts={{ channel }}
            actions={["clearer", "shorten", "friendly", "formal", "fix"]}
            value={body}
            onChange={setBody}
          />
          <p className="rounded-control bg-accent-soft text-accent flex items-start gap-2 px-3 py-2 text-xs">
            <ShieldCheck className="mt-0.5 size-4 shrink-0" aria-hidden />
            {t("messageCompliance")}
          </p>
          <DialogFooter>
            <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>
              <X aria-hidden />
              {tc("cancel")}
            </Button>
            <Button type="submit" variant="primary" disabled={!body.trim() || send.isPending}>
              <Send aria-hidden />
              {t("send")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
