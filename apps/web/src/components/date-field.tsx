"use client";

import { DatePicker } from "@resana/ui/date-picker";
import { controlClass } from "@resana/ui/input";
import { Clock3 } from "lucide-react";
import { useLocale } from "next-intl";
import type { ComponentProps } from "react";

type Picker = Omit<ComponentProps<typeof DatePicker>, "locale" | "value"> & { value: string };

const two = (n: number) => String(n).padStart(2, "0");
const HOURS = Array.from({ length: 24 }, (_, i) => two(i));
const STEPS = Array.from({ length: 12 }, (_, i) => two(i * 5));

function useLang() {
  return useLocale() === "fa" ? ("fa" as const) : ("en" as const);
}

/** A calendar date, `YYYY-MM-DD` or empty, chosen from the reader's own calendar. */
export function DateField({ value, clearable = true, ...props }: Picker) {
  return <DatePicker {...props} clearable={clearable} value={value || null} locale={useLang()} />;
}

/** A time of day, `HH:MM`, in five-minute steps. */
export function TimeField({
  id,
  value,
  onChange,
  disabled,
  label,
}: {
  id?: string;
  value: string;
  onChange: (value: string) => void;
  disabled?: boolean;
  label?: string;
}) {
  const fa = useLang() === "fa";
  const [hour = "09", minute = "00"] = (value || "09:00").split(":");
  const digits = (text: string) =>
    fa ? text.replace(/\d/g, (d) => "۰۱۲۳۴۵۶۷۸۹"[Number(d)] ?? d) : text;
  const minutes = STEPS.includes(minute) ? STEPS : [...STEPS, minute].sort();
  const names = fa ? ["ساعت", "دقیقه"] : ["Hour", "Minute"];
  return (
    <span dir="ltr" className="inline-flex items-center gap-1.5">
      <Clock3 aria-hidden className="text-muted size-4 shrink-0" />
      <select
        id={id}
        aria-label={label ? `${label}: ${names[0]}` : names[0]}
        className={`${controlClass} h-10 w-auto`}
        disabled={disabled}
        value={hour}
        onChange={(e) => onChange(`${e.target.value}:${minute}`)}
      >
        {HOURS.map((h) => (
          <option key={h} value={h}>
            {digits(h)}
          </option>
        ))}
      </select>
      <span aria-hidden>:</span>
      <select
        aria-label={label ? `${label}: ${names[1]}` : names[1]}
        className={`${controlClass} h-10 w-auto`}
        disabled={disabled}
        value={minute}
        onChange={(e) => onChange(`${hour}:${e.target.value}`)}
      >
        {minutes.map((m) => (
          <option key={m} value={m}>
            {digits(m)}
          </option>
        ))}
      </select>
    </span>
  );
}

/** A date with a time as the wall clock shows it, `YYYY-MM-DDTHH:MM`, or empty. */
export function DateTimeField({ value, onChange, ...props }: Picker) {
  const [date = "", time = ""] = value.split("T");
  const at = time.slice(0, 5) || "09:00";
  return (
    <span className="flex flex-wrap items-center gap-2">
      <span className="min-w-40 flex-1">
        <DateField
          {...props}
          value={date}
          onChange={(day) => onChange(day ? `${day}T${at}` : "")}
        />
      </span>
      <TimeField value={at} disabled={!date} onChange={(next) => onChange(`${date}T${next}`)} />
    </span>
  );
}
