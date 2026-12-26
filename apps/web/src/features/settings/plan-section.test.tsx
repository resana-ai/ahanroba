import { fireEvent, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, expect, test, vi } from "vitest";

import { SessionProvider } from "@/components/shell/session-context";
import en from "@/messages/en";
import fa from "@/messages/fa";

import { PlanSection } from "./plan-section";

afterEach(() => vi.unstubAllGlobals());

function page(locale: "en" | "fa", workspace = "first") {
  const org = {
    id: workspace,
    name: "یک",
    name_en: workspace,
    role: workspace === "first" ? "owner" : "viewer",
  };
  const user = {
    sub: "usr_test",
    name: "Sam",
    name_en: "Sam",
    email: "",
    title: "",
    ops: false,
    orgs: [org],
  };
  return (
    <NextIntlClientProvider locale={locale} messages={locale === "en" ? en : fa}>
      <SessionProvider value={{ user, org: workspace ? org : null }}>
        <PlanSection coreUrl="https://core.resana.test" />
      </SessionProvider>
    </NextIntlClientProvider>
  );
}

test.each(["en", "fa"] as const)(
  "distinguishes unconfirmed usage from a zero Core limit in %s",
  async (locale) => {
    const messages = locale === "en" ? en : fa;
    const t = messages.settings.plan;
    const read = vi
      .fn()
      .mockResolvedValueOnce(
        Response.json({
          plan_unavailable: true,
          seats: 1,
          missions: { used: 3, limit: 5, builtin: true, ratio: 0.6 },
        }),
      )
      .mockResolvedValueOnce(
        Response.json({
          plan: "Agency",
          seats: 3,
          missions: { used: 0, limit: 0, builtin: false, ratio: null },
        }),
      )
      .mockResolvedValueOnce(Response.json({ plan: null, seats: 1 }));
    vi.stubGlobal("fetch", read);
    const view = render(page(locale));
    expect(await screen.findByText(t.unavailable)).toBeTruthy();
    expect(screen.queryByText(t.builtin)).toBeNull();
    expect(screen.getByRole("link", { name: t.manage }).getAttribute("href")).toBe(
      "https://core.resana.test/orgs/first",
    );
    fireEvent.click(screen.getByRole("button", { name: messages.common.retry }));
    expect(await screen.findByText("Agency")).toBeTruthy();
    expect(screen.getByText(t.disabled)).toBeTruthy();
    expect(screen.getByText(locale === "en" ? "0 / 0" : "۰ / ۰")).toBeTruthy();
    expect(screen.queryByText(t.builtin)).toBeNull();
    view.rerender(page(locale, "second"));
    expect(screen.queryByText("Agency")).toBeNull();
    expect(await screen.findByText(t.noPlan)).toBeTruthy();
    expect(screen.queryByRole("link", { name: t.manage })).toBeNull();
    expect(read).toHaveBeenCalledTimes(3);
    for (const [url, opts] of read.mock.calls) {
      expect(url).toBe("/api/v1/usage");
      expect(opts.method).toBeUndefined();
    }
  },
);

test("provides a retry for a failed usage request and makes no read without an organization", async () => {
  const read = vi
    .fn()
    .mockRejectedValueOnce(new Error("private network detail"))
    .mockResolvedValueOnce(Response.json({ plan: "Recovered" }));
  vi.stubGlobal("fetch", read);
  const view = render(page("en", ""));
  expect(screen.getByText(en.settings.plan.selectOrg)).toBeTruthy();
  expect(read).not.toHaveBeenCalled();
  view.rerender(page("en"));
  expect((await screen.findByRole("alert")).textContent).toBe(en.settings.plan.failed);
  fireEvent.click(screen.getByRole("button", { name: en.common.retry }));
  expect(await screen.findByText("Recovered")).toBeTruthy();
  expect(screen.queryByRole("alert")).toBeNull();
  expect(read).toHaveBeenCalledTimes(2);
});

test("does not leave an older allowance visible after a failed refresh", async () => {
  const read = vi
    .fn()
    .mockResolvedValueOnce(
      Response.json({
        plan_unavailable: true,
        missions: { used: 2, limit: 5, builtin: true, ratio: 0.4 },
      }),
    )
    .mockRejectedValueOnce(new Error("private upstream response"))
    .mockResolvedValueOnce(
      Response.json({
        plan: "Restored",
        missions: { used: 2, limit: 9, builtin: false, ratio: 0.222 },
      }),
    );
  vi.stubGlobal("fetch", read);
  render(page("en"));
  expect(await screen.findByText(en.settings.plan.unavailable)).toBeTruthy();
  expect(screen.queryByText("2 / 5")).toBeNull();
  const refresh = () => fireEvent.click(screen.getByRole("button", { name: en.common.retry }));
  refresh();
  expect(await screen.findByRole("alert")).toBeTruthy();
  expect(screen.queryByText("2 / 5")).toBeNull();
  expect(screen.queryByText(en.settings.plan.builtin)).toBeNull();
  refresh();
  expect(await screen.findByText("2 / 9")).toBeTruthy();
  expect(screen.queryByRole("alert")).toBeNull();
  expect(read).toHaveBeenCalledTimes(3);
});

test.each(["en", "fa"] as const)(
  "shows shared workspace prices, held capacity and the owner billing route in %s",
  async (locale) => {
    const copy = (locale === "en" ? en : fa).settings.plan;
    const read = vi.fn().mockResolvedValue(
      Response.json({
        self_service: true,
        plan: "ahanroba-recruiter",
        seats: 1,
        records: { used: 19999, reserved: 1, limit: 20000, ratio: 1 },
      }),
    );
    vi.stubGlobal("fetch", read);
    render(page(locale));
    expect(await screen.findByText(copy.exhausted)).toBeTruthy();
    fireEvent.click(screen.getByText(copy.pricing));
    expect(screen.getByText(copy.price.recruiter)).toBeTruthy();
    expect(screen.getByText(copy.price.agency)).toBeTruthy();
    expect(screen.getByText(copy.price.enterprise)).toBeTruthy();
    expect(screen.getByRole("link", { name: copy.manage }).getAttribute("href")).toBe(
      "https://core.resana.test/orgs/first/billing?product=ahanroba",
    );
    expect(read).toHaveBeenCalledTimes(1);
  },
);
