"use client";

import { Button } from "@resana/ui/button";
import { Dialog, DialogContent, DialogFooter } from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { RadioCard, RadioGroup, Switch } from "@resana/ui/toggles";
import { CalendarCheck, Check, NotebookPen, PhoneCall, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { type FormEvent, useState } from "react";

import { DateTimeField } from "@/components/date-field";
import { type Schemas, sendJson } from "@/lib/api/client";
import { tehranInstant, tehranMinute } from "@/lib/tehran-time";
import { useAction } from "@/lib/use-api";

const KINDS = [
  { value: "call", icon: PhoneCall },
  { value: "meeting", icon: CalendarCheck },
  { value: "note", icon: NotebookPen },
] as const;

export function InteractionDialog({
  id,
  open,
  onOpenChange,
}: {
  id: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const t = useTranslations("talent");
  const tt = useTranslations("timeline");
  const tc = useTranslations("common");
  const [kind, setKind] = useState<"call" | "meeting" | "note">("call");
  const [occurredAt, setOccurredAt] = useState(() => tehranMinute());
  const [summary, setSummary] = useState("");
  const [withTask, setWithTask] = useState(false);
  const [taskTitle, setTaskTitle] = useState("");
  const [dueAt, setDueAt] = useState("");
  const occurred = tehranInstant(occurredAt);
  const due = tehranInstant(dueAt);
  const valid = !!summary.trim() && !!occurred && (!withTask || !!due);
  const save = useAction({
    mutationFn: () =>
      sendJson<Schemas["InteractionOut"]>("POST", `/v1/talent/${id}/interactions`, {
        kind,
        occurred_at: occurred,
        summary: summary.trim(),
        next_task:
          withTask && due
            ? {
                kind: "follow_up",
                due_at: due,
                title: taskTitle.trim() || null,
              }
            : null,
      }),
    invalidate: [["talent", id], ["timeline", id], ["tasks"]],
    success: t("interactionSaved"),
    onSuccess: () => onOpenChange(false),
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (valid && !save.isPending) save.mutate(undefined);
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent title={t("logInteraction")} closeLabel={tc("close")}>
        <form onSubmit={submit} className="flex flex-col gap-4">
          <fieldset>
            <legend className="mb-1.5 text-sm font-medium">{t("interactionKind")}</legend>
            <RadioGroup
              value={kind}
              onValueChange={(v) => setKind(v as typeof kind)}
              className="grid grid-cols-3 gap-2"
            >
              {KINDS.map(({ value, icon: Icon }) => (
                <RadioCard key={value} value={value} className="items-center text-center">
                  <Icon className="text-accent size-4" aria-hidden />
                  <span className="text-sm font-medium">{tt(value)}</span>
                </RadioCard>
              ))}
            </RadioGroup>
          </fieldset>
          <Field
            label={t("occurredAt")}
            htmlFor="ix-at"
            hint={tc("tehranTime")}
            error={!occurred && tc("invalidTime")}
          >
            <DateTimeField
              id="ix-at"
              value={occurredAt}
              onChange={setOccurredAt}
              clearable={false}
            />
          </Field>
          <Field label={t("summaryLabel")} htmlFor="ix-summary" required>
            <Textarea
              id="ix-summary"
              rows={4}
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
              maxLength={1000}
              required
            />
          </Field>
          <label className="flex items-center justify-between gap-3 text-sm">
            {t("nextTask")}
            <Switch checked={withTask} onCheckedChange={setWithTask} />
          </label>
          {withTask ? (
            <div className="animate-fade grid gap-3 sm:grid-cols-2">
              <Field label={t("taskTitle")} htmlFor="ix-task">
                <Input
                  id="ix-task"
                  value={taskTitle}
                  onChange={(e) => setTaskTitle(e.target.value)}
                  maxLength={300}
                />
              </Field>
              <Field
                label={t("dueAt")}
                htmlFor="ix-due"
                hint={tc("tehranTime")}
                error={dueAt && !due && tc("invalidTime")}
                required
              >
                <DateTimeField id="ix-due" value={dueAt} onChange={setDueAt} clearable={false} />
              </Field>
            </div>
          ) : null}
          <DialogFooter>
            <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>
              <X aria-hidden />
              {tc("cancel")}
            </Button>
            <Button type="submit" variant="primary" disabled={!valid || save.isPending}>
              <Check aria-hidden />
              {tc("save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
