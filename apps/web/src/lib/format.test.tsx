import {
  formatDate,
  formatList,
  formatMoney,
  formatNumber,
  formatPercent,
  formatYear,
  relativeTime,
} from "@resana/ui/format";
import { renderHook } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";
import { describe, expect, test } from "vitest";

import { useFormat } from "./format";

const at = "2026-10-09T10:00:00Z";

describe("shared formatters", () => {
  test("numbers default to English and use Persian digits and separators in fa", () => {
    expect(formatNumber(1234567)).toBe("1,234,567");
    expect(formatNumber(1234567, "en")).toBe("1,234,567");
    expect(formatNumber(1234567, "fa")).toBe("۱٬۲۳۴٬۵۶۷");
    expect(formatNumber(42, "fa")).toBe("۴۲");
  });

  test("missing numbers render a dash", () => {
    expect(formatNumber(null)).toBe("—");
    expect(formatNumber(undefined, "en")).toBe("—");
    expect(formatNumber(Number.NaN, "en")).toBe("—");
    expect(formatPercent(null)).toBe("—");
    expect(formatMoney(undefined, "toman")).toBe("—");
  });

  test("percentages keep the requested precision", () => {
    expect(formatPercent(0.256, "fa", 1)).toBe("۲۵٫۶٪");
    expect(formatPercent(0.256, "en", 1)).toBe("25.6%");
    expect(formatPercent(0.256, "en")).toBe("26%");
  });

  test("dates default to Gregorian and use the Solar Hijri calendar in Persian", () => {
    expect(formatDate(at)).toBe("9 October 2026");
    expect(formatDate(new Date(at), "en")).toBe("9 October 2026");
    expect(formatDate(at, "fa")).toBe("۱۷ مهر ۱۴۰۵");
    expect(formatDate(at, "fa", true)).toBe("۱۷ مهر ۱۴۰۵ ساعت ۱۳:۳۰");
  });

  test("bad or missing dates render a dash", () => {
    expect(formatDate("not a date")).toBe("—");
    expect(formatDate(null)).toBe("—");
    expect(formatYear(null)).toBe("—");
    expect(relativeTime(undefined)).toBe("—");
  });

  test("years follow the calendar of the locale", () => {
    expect(formatYear(at)).toBe("2026");
    expect(formatYear(at, "fa")).toBe("۱۴۰۵");
  });

  test("relative time picks the largest whole unit", () => {
    const now = new Date(at);
    expect(relativeTime("2026-10-07T10:00:00Z", "fa", now)).toBe("پریروز");
    expect(relativeTime("2026-10-09T07:00:00Z", "en", now)).toBe("3 hours ago");
    expect(relativeTime("2026-10-09T10:00:20Z", "en", now)).toBe("in 20 seconds");
    expect(relativeTime(new Date("2025-10-09T10:00:00Z"), "en", now)).toBe("last year");
  });

  test("money is shown in toman from rials with the caller's unit", () => {
    expect(formatMoney(125000, "toman")).toBe("12,500 toman");
    expect(formatMoney(125000, "تومان", "fa")).toBe("۱۲٬۵۰۰ تومان");
  });

  test("lists use the separator of the locale", () => {
    expect(formatList(["Go", "Python", "SQL"])).toBe("Go, Python, SQL");
    expect(formatList(["Go"], "en")).toBe("Go");
    expect(formatList(["Go", "Python"], "fa")).toMatch(/^Go،\u200f? Python$/);
  });
});

describe("useFormat", () => {
  function Persian({ children }: { children: ReactNode }) {
    return (
      <NextIntlClientProvider locale="fa" messages={{}} timeZone="Asia/Tehran">
        {children}
      </NextIntlClientProvider>
    );
  }

  function English({ children }: { children: ReactNode }) {
    return (
      <NextIntlClientProvider locale="en" messages={{}} timeZone="Asia/Tehran">
        {children}
      </NextIntlClientProvider>
    );
  }

  test("binds every formatter to the active Persian locale", () => {
    const { result } = renderHook(() => useFormat(), { wrapper: Persian });
    expect(result.current.locale).toBe("fa");
    expect(result.current.n(1500)).toBe("۱٬۵۰۰");
    expect(result.current.pct(0.5)).toBe("۵۰٪");
    expect(result.current.date(at)).toBe("۱۷ مهر ۱۴۰۵");
    expect(result.current.ago(new Date(Date.now() - 2 * 86400 * 1000).toISOString())).toBe(
      "پریروز",
    );
    expect(result.current.digits("09:00–21:30")).toBe("۰۹:۰۰–۲۱:۳۰");
    expect(result.current.list(["Go", "SQL"])).toMatch(/^Go،\u200f? SQL$/);
  });

  test("switches to English", () => {
    const { result } = renderHook(() => useFormat(), { wrapper: English });
    expect(result.current.locale).toBe("en");
    expect(result.current.n(1500)).toBe("1,500");
    expect(result.current.list(["Go", "SQL"])).toBe("Go, SQL");
    expect(result.current.date(at, true)).toBe("9 October 2026 at 13:30");
    expect(result.current.digits("09:00–21:30")).toBe("09:00–21:30");
  });
});
