"use client";

import { cn } from "@resana/ui/cn";
import { X } from "lucide-react";
import { useTranslations } from "next-intl";
import { type KeyboardEvent, useState } from "react";

export function ChipInput({
  value,
  onChange,
  placeholder,
  id,
  className,
  tone = "sky",
}: {
  value: string[];
  onChange: (next: string[]) => void;
  placeholder?: string;
  id?: string;
  className?: string;
  tone?: "sky" | "violet" | "copper";
}) {
  const t = useTranslations("common");
  const [draft, setDraft] = useState("");
  const commit = () => {
    const parts = draft
      .split(/[,،]/)
      .map((s) => s.trim())
      .filter(Boolean);
    if (parts.length) onChange([...value, ...parts.filter((p) => !value.includes(p))]);
    setDraft("");
  };
  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter" || e.key === "," || e.key === "،") {
      e.preventDefault();
      commit();
    }
    if (e.key === "Backspace" && !draft && value.length) onChange(value.slice(0, -1));
  };
  return (
    <div
      className={cn(
        "rounded-control border-line bg-surface focus-within:border-accent focus-within:ring-accent/25 flex min-h-10 flex-wrap items-center gap-1.5 border px-2 py-1.5 text-sm transition focus-within:ring-2",
        className,
      )}
    >
      {value.map((item) => (
        <span
          key={item}
          className={cn(
            "inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium",
            tone === "sky" && "bg-sky/12 dark:text-sky text-sky-700",
            tone === "violet" && "bg-violet/12 text-violet-700 dark:text-violet-300",
            tone === "copper" && "bg-copper/15 text-copper-700 dark:text-copper",
          )}
        >
          {item}
          <button
            type="button"
            onClick={() => onChange(value.filter((v) => v !== item))}
            className="rounded-full opacity-70 hover:opacity-100"
            aria-label={`${t("remove")} ${item}`}
          >
            <X className="size-3" aria-hidden />
          </button>
        </span>
      ))}
      <input
        id={id}
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        onKeyDown={onKey}
        onBlur={commit}
        placeholder={value.length ? undefined : placeholder}
        className="placeholder:text-muted h-7 min-w-24 flex-1 bg-transparent outline-none"
      />
    </div>
  );
}
