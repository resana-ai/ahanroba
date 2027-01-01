import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";
import { afterEach, expect, test, vi } from "vitest";

import en from "@/messages/en";
import fa from "@/messages/fa";

import { ReportsPage } from "./reports/reports-page";
import { InteractionDialog } from "./talent/interaction";
import { TasksPage } from "./tasks/tasks-page";

vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams() }));
vi.mock("@/i18n/navigation", () => ({ Link: ({ children }: { children: ReactNode }) => children }));
vi.mock("@/components/shell/session-context", () => ({
  useSession: () => ({ user: { sub: "owner" }, atLeast: () => true }),
}));
vi.mock("@/components/page-header", () => ({
  PageHeader: ({ actions }: { actions?: ReactNode }) => actions ?? null,
}));
vi.mock("@/lib/paged", () => ({ usePaged: () => ({ items: [], isLoading: true }) }));
vi.mock("@/lib/members", () => ({ useMembers: () => ({ data: [] }) }));
vi.mock("@/components/date-field", () => {
  type Props = { id: string; value: string; onChange: (value: string) => void };
  function Input({ id, value, onChange }: Props) {
    return <input id={id} value={value} onChange={(event) => onChange(event.target.value)} />;
  }
  return { DateField: Input, DateTimeField: Input };
});

function show(view: ReactNode, locale: "en" | "fa" = "en") {
  const send = vi.fn<typeof fetch>().mockImplementation(async () => Response.json({ items: [] }));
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
      <NextIntlClientProvider
        locale={locale}
        timeZone="Asia/Tehran"
        messages={locale === "en" ? en : fa}
      >
        {view}
      </NextIntlClientProvider>
    </QueryClientProvider>,
  );
  return send;
}

const enter = (id: string, value: string) =>
  fireEvent.change(document.getElementById(id)!, { target: { value } });

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

test.each(["en", "fa"] as const)("preserves the selected Tehran task time in %s", async (lang) => {
  const words = lang === "en" ? en : fa;
  const send = show(<TasksPage />, lang);
  fireEvent.click(screen.getByRole("button", { name: words.tasks.new }));
  enter("task-title", "Review application");
  enter("task-due", "2027-03-15T22:00");
  fireEvent.click(screen.getByRole("button", { name: words.common.create }));
  await waitFor(() => expect(send).toHaveBeenCalledTimes(1));
  expect(JSON.parse(String(send.mock.calls[0]![1]?.body))).toMatchObject({
    due_at: "2027-03-15T18:30:00.000Z",
  });
});

test("the skipped midnight on a historic clock change cannot move an interaction silently", () => {
  const send = show(<InteractionDialog id="one" open onOpenChange={vi.fn()} />);
  enter("ix-summary", "Talked to hiring team");
  enter("ix-at", "2021-03-22T00:15");
  const save = screen.getByRole<HTMLButtonElement>("button", { name: en.common.save });
  expect(save.disabled).toBe(true);
  fireEvent.submit(save.form!);
  expect(send).not.toHaveBeenCalled();
  enter("ix-at", "2021-03-22T01:15");
  expect(save.disabled).toBe(false);
});

test("an interaction and its follow-up use the offset on each chosen day", async () => {
  const close = vi.fn();
  const send = show(<InteractionDialog id="one" open onOpenChange={close} />);
  enter("ix-at", "2021-07-10T12:15");
  enter("ix-summary", "Discussed the role");
  fireEvent.click(screen.getByRole("switch"));
  enter("ix-due", "2027-03-16T00:05");
  fireEvent.click(screen.getByRole("button", { name: en.common.save }));
  await waitFor(() => expect(close).toHaveBeenCalledWith(false));
  expect(JSON.parse(String(send.mock.calls[0]![1]?.body))).toMatchObject({
    occurred_at: "2021-07-10T07:45:00.000Z",
    next_task: { due_at: "2027-03-15T20:35:00.000Z" },
  });
});

test("a selected report day includes Tehran midnight through its last microsecond", async () => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2027-01-01T21:05:00Z"));
  const send = show(<ReportsPage />);
  expect((document.getElementById("rep-to") as HTMLInputElement).value).toBe("2027-01-02");
  enter("rep-from", "2027-01-02");
  await waitFor(() => {
    const url = new URL(String(send.mock.calls.at(-1)?.[0]), "https://app.test");
    expect(url.searchParams.get("from")).toBe("2027-01-01T20:30:00.000Z");
    expect(url.searchParams.get("to")).toBe("2027-01-02T20:29:59.999999Z");
  });
});
