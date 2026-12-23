"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { cn } from "@resana/ui/cn";
import { Input } from "@resana/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@resana/ui/popover";
import { useQuery } from "@tanstack/react-query";
import { Check, Plus, Tag } from "lucide-react";
import { useTranslations } from "next-intl";
import { type ReactNode, useState } from "react";

import { api, type Schemas, sendJson } from "@/lib/api/client";
import { useAction } from "@/lib/use-api";

export type TagItem = Schemas["TagOut"];

export const TAG_COLORS = ["sky", "violet", "copper", "green", "red", "ink"] as const;

const SWATCH: Record<string, string> = {
  sky: "bg-sky",
  violet: "bg-violet",
  copper: "bg-copper",
  green: "bg-success",
  red: "bg-red-copper",
  ink: "bg-ink-700",
};

const TONE: Record<string, "sky" | "violet" | "copper" | "success" | "danger" | "neutral"> = {
  sky: "sky",
  violet: "violet",
  copper: "copper",
  green: "success",
  red: "danger",
  ink: "neutral",
};

export function useTags() {
  return useQuery({
    queryKey: ["tags"],
    queryFn: async () => (await api.GET("/v1/tags")).data ?? [],
  });
}

export function TagBadge({ tag }: { tag: TagItem }) {
  return (
    <Badge tone={TONE[tag.color] ?? "neutral"}>
      <span
        aria-hidden
        className={cn("size-1.5 rounded-full", SWATCH[tag.color] ?? "bg-ink-400")}
      />
      {tag.name}
    </Badge>
  );
}

export function TagPicker({
  trigger,
  onPick,
  active,
  open: controlled,
  onOpenChange,
}: {
  trigger: ReactNode;
  onPick: (tag: TagItem) => void;
  active?: string[];
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
}) {
  const t = useTranslations("tags");
  const tags = useTags();
  const [uncontrolled, setUncontrolled] = useState(false);
  const open = controlled ?? uncontrolled;
  const setOpen = (next: boolean) => {
    setUncontrolled(next);
    onOpenChange?.(next);
  };
  const [name, setName] = useState("");
  const [color, setColor] = useState<(typeof TAG_COLORS)[number]>("sky");
  const create = useAction({
    mutationFn: () => sendJson<TagItem>("POST", "/v1/tags", { name: name.trim(), color }),
    invalidate: [["tags"]],
    onSuccess: (tag) => {
      setName("");
      setOpen(false);
      onPick(tag);
    },
  });
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>{trigger}</PopoverTrigger>
      <PopoverContent className="w-72 p-0">
        <p className="border-line text-muted border-b px-3 py-2 text-xs font-medium">{t("pick")}</p>
        <ul className="max-h-60 scrollbar-thin overflow-y-auto p-1">
          {tags.data?.length === 0 ? (
            <li className="text-muted px-3 py-4 text-center text-xs">{t("none")}</li>
          ) : null}
          {tags.data?.map((tag) => (
            <li key={tag.id}>
              <button
                type="button"
                onClick={() => {
                  setOpen(false);
                  onPick(tag);
                }}
                className="rounded-control hover:bg-accent-soft focus-visible:bg-accent-soft flex w-full items-center gap-2 px-2 py-1.5 text-start text-sm"
              >
                <Tag className="text-muted size-3.5" aria-hidden />
                <span className="flex-1 truncate">{tag.name}</span>
                {active?.includes(tag.id) ? (
                  <Check className="text-accent size-4" aria-hidden />
                ) : null}
              </button>
            </li>
          ))}
        </ul>
        <form
          className="border-line flex flex-col gap-2 border-t p-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (name.trim()) create.mutate(undefined);
          }}
        >
          <label htmlFor="new-tag" className="text-xs font-medium">
            {t("create")}
          </label>
          <div className="flex gap-2">
            <Input
              id="new-tag"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder={t("namePlaceholder")}
              maxLength={80}
              className="h-9"
            />
            <Button
              type="submit"
              size="icon-sm"
              variant="soft"
              disabled={!name.trim() || create.isPending}
              aria-label={t("create")}
            >
              <Plus aria-hidden />
            </Button>
          </div>
          <div className="flex gap-1.5" role="radiogroup" aria-label={t("color")}>
            {TAG_COLORS.map((c) => (
              <button
                key={c}
                type="button"
                role="radio"
                aria-checked={color === c}
                aria-label={t(`colors.${c}`)}
                onClick={() => setColor(c)}
                className={cn(
                  "size-6 rounded-full border-2 border-transparent transition",
                  SWATCH[c],
                  color === c && "border-fg",
                )}
              />
            ))}
          </div>
        </form>
      </PopoverContent>
    </Popover>
  );
}
