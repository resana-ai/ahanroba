import { formatDate } from "@resana/ui/format";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";
import { afterEach, expect, test, vi } from "vitest";

import en from "@/messages/en";
import fa from "@/messages/fa";

import { InboxPage } from "./inbox-page";

const canWrite = vi.hoisted(() => vi.fn(() => true));
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams() }));
vi.mock("@/i18n/navigation", () => ({ Link: ({ children }: { children: ReactNode }) => children }));
vi.mock("@/components/shell/session-context", () => ({
  useSession: () => ({ user: { sub: "recruiter" }, atLeast: canWrite }),
}));
vi.mock("@/components/page-header", () => ({ PageHeader: () => null }));
vi.mock("@/lib/members", () => ({
  useMembers: () => ({ data: [] }),
  useMemberName: () => () => null,
}));
vi.mock("@resana/ui/toast", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

afterEach(() => {
  canWrite.mockReturnValue(true);
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

function review(locale: "en" | "fa", failFirst = false) {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-10-01T12:00:00Z"));
  const messages = locale === "fa" ? fa : en;
  const labels = messages.inbox;
  const calls: { path: string; key: string | null; body: unknown }[] = [];
  const rows = ["Mina", "Dara"].map((name) => ({
    id: name.toLowerCase(),
    display_name: name,
    campaign_id: "current",
    campaign_name: "Autumn",
    channel: "email",
    reply_class: "auto_reply",
    confidence: 0.92,
    needs_review: true,
    received_at: "2026-10-01T10:00:00Z",
    confirmed_return_date: null as string | null,
  }));
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
  vi.stubGlobal(
    "fetch",
    vi.fn<typeof fetch>().mockImplementation(async (input, init) => {
      const path = new URL(String(input), "https://app.test").pathname;
      if (path === "/api/v1/inbox") return Response.json({ items: rows });
      const reply = rows.find((row) => path.split("/")[4] === row.id);
      if (!reply) throw new Error("Unexpected thread");
      if (init?.method === "POST") {
        const body = JSON.parse(String(init.body)) as { return_date: string };
        calls.push({ path, key: new Headers(init.headers).get("Idempotency-Key"), body });
        if (failFirst && calls.length === 1) {
          return Response.json({ type: "/core-unavailable", title: "Busy" }, { status: 503 });
        }
        reply.confirmed_return_date = body.return_date;
        reply.needs_review = false;
        return Response.json(body);
      }
      return Response.json({
        ...reply,
        body: `Review ${reply.display_name}`,
        outbound: [],
        return_window: reply.needs_review ? { first: "2026-10-02", last: "2027-01-29" } : null,
      });
    }),
  );
  render(
    <QueryClientProvider client={new QueryClient()}>
      <NextIntlClientProvider locale={locale} timeZone="Asia/Tehran" messages={messages}>
        <InboxPage />
      </NextIntlClientProvider>
    </QueryClientProvider>,
  );
  async function open(name: string) {
    fireEvent.click(await screen.findByRole("button", { name: new RegExp(name) }));
    await screen.findByText(`Review ${name}`);
  }
  function pick() {
    fireEvent.click(screen.getByRole("button", { name: labels.returnDate }));
    const calendar = within(screen.getByRole("dialog"));
    const today = calendar.getByRole<HTMLButtonElement>("gridcell", {
      name: locale === "fa" ? "۹" : "1",
    });
    expect(today.disabled).toBe(true);
    fireEvent.click(calendar.getByRole("gridcell", { name: locale === "fa" ? "۱۰" : "2" }));
  }
  const submit = () =>
    screen.getByRole<HTMLButtonElement>("button", { name: labels.confirmReturn });
  return { open, pick, submit, calls, labels };
}

test.each(["en", "fa"] as const)(
  "the reviewer confirms the same day in either calendar and can reopen it in %s",
  async (locale) => {
    const { open, pick, submit, calls, labels } = review(locale);
    await open("Mina");
    const group = within(screen.getByRole("group", { name: labels.reclassify }));
    const auto = group.getByRole<HTMLButtonElement>("button", { name: labels.class.auto_reply });
    expect(auto.disabled).toBe(true);
    expect(submit().disabled).toBe(true);
    pick();
    expect(calls).toEqual([]);
    expect(submit().disabled).toBe(false);
    await open("Dara");
    expect(submit().disabled).toBe(true);
    pick();
    fireEvent.click(submit());
    const saved = labels.returnConfirmed.replace(
      "{date}",
      formatDate("2026-10-02T12:00:00", locale),
    );
    await screen.findByText(saved);
    expect(calls).toEqual([
      {
        path: "/api/v1/inbox/dara/confirm-return",
        key: expect.any(String),
        body: { return_date: "2026-10-02" },
      },
    ]);
    await open("Mina");
    await open("Dara");
    await screen.findByText(saved);
    expect(screen.queryByRole("button", { name: labels.confirmReturn })).toBeNull();
    expect(calls).toHaveLength(1);
  },
);

test("a failed confirmation keeps the date and reuses the logical write on retry", async () => {
  const { open, pick, submit, calls, labels } = review("fa", true);
  await open("Mina");
  pick();
  fireEvent.click(submit());
  await screen.findByText(labels.returnRetry);
  expect(submit().disabled).toBe(false);
  expect(screen.getByRole("button", { name: labels.returnDate }).textContent).toContain("۱۰ مهر");
  fireEvent.click(submit());
  await waitFor(() => expect(calls).toHaveLength(2));
  expect(calls[1]).toEqual(calls[0]);
  await screen.findByText(
    labels.returnConfirmed.replace("{date}", formatDate("2026-10-02T12:00:00", "fa")),
  );
});

test("a read-only thread offers no confirmation action", async () => {
  canWrite.mockReturnValue(false);
  const { open, calls, labels } = review("en");
  await open("Dara");
  expect(screen.queryByRole("button", { name: labels.returnDate })).toBeNull();
  expect(screen.queryByRole("button", { name: labels.confirmReturn })).toBeNull();
  expect(calls).toEqual([]);
});
