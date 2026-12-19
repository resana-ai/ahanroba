export type Locale = "en" | "fa";

const tag = (locale: Locale): string => (locale === "fa" ? "fa-IR-u-ca-persian" : "en-GB");

export function formatNumber(value: number | null | undefined, locale: Locale = "en"): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return new Intl.NumberFormat(locale === "fa" ? "fa-IR" : "en-US").format(value);
}

export function formatPercent(
  value: number | null | undefined,
  locale: Locale = "en",
  digits = 0,
): string {
  if (value === null || value === undefined) return "—";
  return new Intl.NumberFormat(locale === "fa" ? "fa-IR" : "en-US", {
    style: "percent",
    maximumFractionDigits: digits,
  }).format(value);
}

export function formatDate(
  value: string | Date | null | undefined,
  locale: Locale = "en",
  withTime = false,
): string {
  if (!value) return "—";
  const d = typeof value === "string" ? new Date(value) : value;
  if (Number.isNaN(d.getTime())) return "—";
  return new Intl.DateTimeFormat(tag(locale), {
    year: "numeric",
    month: "long",
    day: "numeric",
    ...(withTime ? { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Tehran" } : {}),
  }).format(d);
}

export function formatYear(value: string | null | undefined, locale: Locale = "en"): string {
  if (!value) return "—";
  return new Intl.DateTimeFormat(tag(locale), { year: "numeric" }).format(new Date(value));
}

export function relativeTime(
  value: string | Date | null | undefined,
  locale: Locale = "en",
  now: Date = new Date(),
): string {
  if (!value) return "—";
  const d = typeof value === "string" ? new Date(value) : value;
  const diff = (d.getTime() - now.getTime()) / 1000;
  const rtf = new Intl.RelativeTimeFormat(locale === "fa" ? "fa-IR" : "en", { numeric: "auto" });
  const units: [Intl.RelativeTimeFormatUnit, number][] = [
    ["year", 31536000],
    ["month", 2592000],
    ["week", 604800],
    ["day", 86400],
    ["hour", 3600],
    ["minute", 60],
  ];
  for (const [unit, seconds] of units) {
    if (Math.abs(diff) >= seconds) return rtf.format(Math.round(diff / seconds), unit);
  }
  return rtf.format(Math.round(diff), "second");
}

export function formatList(items: string[], locale: Locale = "en"): string {
  return new Intl.ListFormat(locale === "fa" ? "fa-IR" : "en-US", {
    style: "narrow",
    type: "conjunction",
  }).format(items);
}

export function formatMoney(
  amount: number | null | undefined,
  unit: string,
  locale: Locale = "en",
): string {
  if (amount === null || amount === undefined) return "—";
  return `${formatNumber(Math.round(amount / 10), locale)} ${unit}`;
}
