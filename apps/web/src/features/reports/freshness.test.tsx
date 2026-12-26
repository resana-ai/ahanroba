import { render, screen, within } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";
import { expect, test, vi } from "vitest";

import en from "@/messages/en";
import fa from "@/messages/fa";

import { countOf, type FreshnessData, FreshnessReport, QUIET_BUCKETS, shareOf } from "./freshness";

vi.mock("@/i18n/navigation", () => ({
  Link: ({ href, children, ...rest }: { href: string; children: ReactNode }) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));

const DATA: FreshnessData = {
  kind: "freshness",
  as_of: "2026-11-12T08:00:00+00:00",
  quiet_days: 180,
  total: 200,
  quiet: { records: 68, share: 0.34 },
  resume_age: [
    { bucket: "fresh", records: 60 },
    { bucket: "recent", records: 50 },
    { bucket: "aging", records: 40 },
    { bucket: "stale", records: 30 },
    { bucket: "none", records: 20 },
  ],
  last_contact: [
    { bucket: "d30", records: 52 },
    { bucket: "d90", records: 48 },
    { bucket: "d180", records: 32 },
    { bucket: "d365", records: 36 },
    { bucket: "older", records: 30 },
    { bucket: "never", records: 2 },
  ],
  completeness: [
    { field: "headline", records: 190, share: 0.95 },
    { field: "location", records: 160, share: 0.8 },
    { field: "skills", records: 150, share: 0.75 },
    { field: "experience", records: 120, share: 0.6 },
    { field: "resume", records: 110, share: 0.55 },
    { field: "contact", records: 180, share: 0.9 },
  ],
  pools: [
    { pool_id: "pool_a", name: "Backend Tehran", members: 40, quiet: 22, share: 0.55 },
    { pool_id: "pool_b", name: "Design", members: 10, quiet: 0, share: 0 },
  ],
  sources: [
    { source: "cv_upload", records: 120, quiet: 30, share: 0.25 },
    { source: "partner_feed", records: 80, quiet: 38, share: 0.475 },
  ],
};

function show(locale: "en" | "fa", data: FreshnessData = DATA, canOpen = true) {
  return render(
    <NextIntlClientProvider locale={locale} messages={locale === "fa" ? fa : en}>
      <FreshnessReport data={data} canOpen={canOpen} />
    </NextIntlClientProvider>,
  );
}

test("the helpers add buckets up and refuse to divide by an empty bank", () => {
  expect(countOf(DATA.resume_age, ["aging", "stale"])).toBe(70);
  expect(countOf(DATA.resume_age, ["missing"])).toBe(0);
  expect(shareOf(50, 200)).toBe(0.25);
  expect(shareOf(0, 0)).toBeNull();
  expect([...QUIET_BUCKETS].sort()).toEqual(["d365", "never", "older"]);
});

test("the headline says how many went quiet and leads to them", () => {
  show("en");
  expect(screen.getByText("Quiet for 180 days")).toBeTruthy();
  expect(screen.getByText("68")).toBeTruthy();
  expect(screen.getByText(/34% of the bank/)).toBeTruthy();
  expect(screen.getByRole("link", { name: "See them" }).getAttribute("href")).toBe(
    "/talent?activity=quiet",
  );
  expect(screen.getByText("CVs over two years old")).toBeTruthy();
  expect(screen.getByText("20 more have no CV date")).toBeTruthy();
  expect(screen.getAllByText("90%")).toHaveLength(2);
  expect(screen.getByText("180 records")).toBeTruthy();
});

test("someone who cannot open the bank sees the number without the link", () => {
  show("en", DATA, false);
  expect(screen.getByText(/34% of the bank/)).toBeTruthy();
  expect(screen.queryByRole("link", { name: "See them" })).toBeNull();
});

test("every bucket is a row of text, and quiet buckets wear the quiet colour", () => {
  const { container } = show("en");
  const ages = container.querySelector('[data-chart="cv-age"]') as HTMLElement;
  expect(within(ages).getAllByRole("listitem")).toHaveLength(5);
  expect(within(ages).getByText("Under 6 months")).toBeTruthy();
  expect(within(ages).getByText("30%")).toBeTruthy();
  const contact = container.querySelector('[data-chart="last-contact"]') as HTMLElement;
  const rows = within(contact).getAllByRole("listitem");
  expect(rows).toHaveLength(6);
  const tones = rows.map((row) => row.querySelector("[aria-hidden] > span")?.className ?? "");
  expect(tones.slice(0, 3).every((tone) => tone.includes("bg-sky-700"))).toBe(true);
  expect(tones.slice(3).every((tone) => tone.includes("bg-copper-700"))).toBe(true);
  expect(screen.getByText("In touch")).toBeTruthy();
  expect(screen.getByText("Quiet", { selector: "li" })).toBeTruthy();
});

test("pools link to themselves and an unknown source keeps its own name", () => {
  show("en");
  const pools = screen.getByRole("table", { name: "Quiet people by pool" });
  expect(within(pools).getByRole("link", { name: "Backend Tehran" }).getAttribute("href")).toBe(
    "/pools/pool_a",
  );
  expect(within(pools).getByText("55%")).toBeTruthy();
  const sources = screen.getByRole("table", { name: "Quiet people by source" });
  expect(within(sources).getByText("Uploaded CV")).toBeTruthy();
  expect(within(sources).getByText("partner_feed")).toBeTruthy();
});

test("in Persian the numbers are Persian and the pools table goes when there are none", () => {
  show("fa", { ...DATA, pools: [] });
  expect(screen.getByText("۱۸۰ روز بی‌تعامل")).toBeTruthy();
  expect(screen.getByText("۶۸")).toBeTruthy();
  expect(screen.getByText(/۳۴٪ از بانک/)).toBeTruthy();
  expect(screen.getByText("۲۰ رکورد دیگر تاریخ رزومه ندارد")).toBeTruthy();
  expect(screen.queryByRole("table", { name: "افراد بی‌تعامل به تفکیک استخر" })).toBeNull();
});

test("an empty share shows a dash, not a percentage", () => {
  show("en", {
    ...DATA,
    total: 0,
    quiet: { records: 0, share: null },
    completeness: DATA.completeness.map((c) => ({ ...c, records: 0, share: null })),
    pools: [{ pool_id: "pool_c", name: "Empty", members: 0, quiet: 0, share: null }],
    sources: [],
  });
  expect(screen.queryByText(/of the bank/)).toBeNull();
  expect(screen.getAllByText("—").length).toBeGreaterThan(6);
});
