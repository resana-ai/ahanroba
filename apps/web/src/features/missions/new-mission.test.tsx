import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, expect, test, vi } from "vitest";

import en from "@/messages/en";
import fa from "@/messages/fa";
import { NewMission } from "./new-mission";

const push = vi.hoisted(() => vi.fn());
vi.mock("@/i18n/navigation", () => ({ useRouter: () => ({ push }) }));
vi.mock("@/components/page-header", () => ({ PageHeader: () => null }));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  push.mockClear();
});

test.each(["en", "fa"] as const)(
  "keeps the edited assessment budget and target until both are valid in %s",
  async (locale) => {
    const messages = locale === "en" ? en : fa;
    const send = vi.fn<typeof fetch>().mockResolvedValue(Response.json({ id: "new" }));
    vi.stubGlobal("fetch", send);
    vi.stubGlobal(
      "ResizeObserver",
      class {
        observe() {}
        unobserve() {}
        disconnect() {}
      },
    );
    render(
      <QueryClientProvider client={new QueryClient()}>
        <NextIntlClientProvider locale={locale} messages={messages}>
          <NewMission />
        </NextIntlClientProvider>
      </QueryClientProvider>,
    );
    const t = messages.missions;
    const start = screen.getByRole<HTMLButtonElement>("button", { name: t.start });
    const budget = screen.getByLabelText<HTMLInputElement>(t.maxAssessed, { exact: false });
    const target = screen.getByLabelText<HTMLInputElement>(t.targetCount, { exact: false });
    const brief = screen.getByRole("textbox", { name: t.brief });
    fireEvent.change(brief, { target: { value: "Warehouse dispatch coordinator" } });
    expect(start.disabled).toBe(false);
    for (const value of ["", "0", "9", "2.5", "2e2", "۲۰۰۱"]) {
      fireEvent.change(budget, { target: { value } });
      expect(budget.value).toBe(value);
      expect(start.disabled).toBe(true);
      fireEvent.submit(budget.form!);
    }
    fireEvent.change(budget, { target: { value: "۱۲۵" } });
    for (const value of ["", "101", "١٥x"]) {
      fireEvent.change(target, { target: { value } });
      expect(target.value).toBe(value);
      expect(start.disabled).toBe(true);
    }
    expect(send).not.toHaveBeenCalled();
    fireEvent.change(target, { target: { value: "٣٥" } });
    expect(start.disabled).toBe(false);
    fireEvent.click(start);
    await waitFor(() => expect(push).toHaveBeenCalledWith("/missions/new"));
    expect(send).toHaveBeenCalledTimes(1);
    const [url, options] = send.mock.calls[0]!;
    expect(url).toBe("/api/v1/missions");
    expect(JSON.parse(String(options?.body))).toMatchObject({
      brief: "Warehouse dispatch coordinator",
      target_count: 35,
      budget: { max_assessed: 125 },
    });
  },
);
