"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Dialog, DialogContent, DialogFooter } from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@resana/ui/popover";
import { RadioCard, RadioGroup } from "@resana/ui/toggles";
import { useQuery } from "@tanstack/react-query";
import { Bell, BellOff, Bookmark, Check, Trash2, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { type FormEvent, useState } from "react";

import { api, type Schemas, sendJson } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useAction } from "@/lib/use-api";

type Saved = Schemas["SavedSearchOut"];
const CADENCES = ["none", "daily", "weekly"] as const;

export function useSavedSearches() {
  return useQuery({
    queryKey: ["saved-searches"],
    queryFn: async () => (await api.GET("/v1/saved-searches")).data ?? [],
  });
}

export function SavedSearches({
  entries,
  onRun,
}: {
  entries: Saved[] | undefined;
  onRun: (saved: Saved) => void;
}) {
  const t = useTranslations("search.saved");
  const f = useFormat();
  const [open, setOpen] = useState(false);
  const remove = useAction({
    mutationFn: (id: string) => sendJson<void>("DELETE", `/v1/saved-searches/${id}`),
    invalidate: [["saved-searches"]],
  });
  const alert = useAction({
    mutationFn: (input: { id: string; alert: string }) =>
      sendJson<Saved>("PATCH", `/v1/saved-searches/${input.id}`, { alert: input.alert }),
    invalidate: [["saved-searches"]],
  });
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button variant="outline" size="sm">
          <Bookmark aria-hidden />
          {t("title")}
          {entries?.length ? (
            <span className="num text-muted text-xs">{f.n(entries.length)}</span>
          ) : null}
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-96 p-0">
        <p className="border-line border-b px-4 py-3 text-sm font-bold">{t("title")}</p>
        <ul className="max-h-96 scrollbar-thin overflow-y-auto">
          {entries?.length === 0 ? (
            <li className="text-muted px-4 py-8 text-center text-sm">{t("empty")}</li>
          ) : null}
          {entries?.map((s) => (
            <li
              key={s.id}
              className="border-line flex items-center gap-2 border-b px-3 py-2 last:border-0"
            >
              <button
                type="button"
                className="rounded-control hover:bg-accent-soft flex min-w-0 flex-1 flex-col items-start px-1 py-1 text-start"
                onClick={() => {
                  setOpen(false);
                  onRun(s);
                }}
              >
                <span className="truncate text-sm font-medium">{s.name}</span>
                <span className="text-muted truncate text-xs">
                  {s.query_text || t("filtersOnly")}
                </span>
                {s.alert !== "none" && s.last_alert_at ? (
                  <span className="text-muted text-[0.7rem]">
                    {t("lastAlert", { count: s.last_alert_count, when: f.ago(s.last_alert_at) })}
                  </span>
                ) : null}
              </button>
              {s.alert !== "none" ? <Badge tone="sky">{t(`cadence.${s.alert}`)}</Badge> : null}
              <Button
                size="icon-sm"
                variant="ghost"
                disabled={s.scope === "network" && s.alert === "none"}
                title={s.scope === "network" ? t("networkOnly") : undefined}
                onClick={() =>
                  alert.mutate({ id: s.id, alert: s.alert === "none" ? "daily" : "none" })
                }
                aria-label={
                  s.alert === "none"
                    ? t("enableAlert", { name: s.name })
                    : t("disableAlert", { name: s.name })
                }
              >
                {s.alert === "none" ? <Bell aria-hidden /> : <BellOff aria-hidden />}
              </Button>
              <Button
                size="icon-sm"
                variant="ghost"
                onClick={() => remove.mutate(s.id)}
                aria-label={t("delete", { name: s.name })}
              >
                <Trash2 aria-hidden />
              </Button>
            </li>
          ))}
        </ul>
      </PopoverContent>
    </Popover>
  );
}

export function SaveSearchDialog({
  open,
  onOpenChange,
  query,
  scope,
  filters,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  query: string;
  scope: Schemas["SearchScope"];
  filters: Record<string, unknown>;
}) {
  const t = useTranslations("search.saved");
  const tc = useTranslations("common");
  const [name, setName] = useState(query.slice(0, 120));
  const [cadence, setCadence] = useState<(typeof CADENCES)[number]>(
    scope === "network" ? "none" : "daily",
  );
  const save = useAction({
    mutationFn: () =>
      sendJson<Saved>("POST", "/v1/saved-searches", {
        name: name.trim(),
        query_text: query,
        filters,
        scope,
        alert: cadence,
      }),
    invalidate: [["saved-searches"]],
    success: t("savedToast"),
    onSuccess: () => onOpenChange(false),
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (name.trim()) save.mutate(undefined);
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        title={t("saveTitle")}
        description={t(scope === "network" ? "networkOnly" : "saveHint")}
        closeLabel={tc("close")}
      >
        <form onSubmit={submit} className="flex flex-col gap-4">
          <Field label={t("name")} htmlFor="saved-name" required>
            <Input
              id="saved-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              maxLength={200}
              required
            />
          </Field>
          <fieldset hidden={scope === "network"} disabled={scope === "network"}>
            <legend className="mb-1.5 text-sm font-medium">{t("alert")}</legend>
            <RadioGroup
              value={cadence}
              onValueChange={(v) => setCadence(v as typeof cadence)}
              className="grid grid-cols-3 gap-2"
            >
              {CADENCES.map((c) => (
                <RadioCard key={c} value={c} className="items-center text-center">
                  <span className="text-sm font-medium">{t(`cadence.${c}`)}</span>
                </RadioCard>
              ))}
            </RadioGroup>
          </fieldset>
          <DialogFooter>
            <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>
              <X aria-hidden />
              {tc("cancel")}
            </Button>
            <Button type="submit" variant="primary" disabled={!name.trim() || save.isPending}>
              <Check aria-hidden />
              {tc("save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
