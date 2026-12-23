"use client";

import {
  formatDate,
  formatList,
  formatNumber,
  formatPercent,
  relativeTime,
  type Locale,
} from "@resana/ui/format";
import { useLocale } from "next-intl";

export function useFormat() {
  const locale = useLocale() as Locale;
  return {
    locale,
    n: (v: number | null | undefined) => formatNumber(v, locale),
    pct: (v: number | null | undefined, digits = 0) => formatPercent(v, locale, digits),
    date: (v: string | null | undefined, withTime = false) => formatDate(v, locale, withTime),
    ago: (v: string | null | undefined) => relativeTime(v, locale),
    list: (items: string[]) => formatList(items, locale),
    digits: (v: string) =>
      locale === "fa" ? v.replace(/[0-9]/g, (d) => "۰۱۲۳۴۵۶۷۸۹"[Number(d)] ?? d) : v,
  };
}
