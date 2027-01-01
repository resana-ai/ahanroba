import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";
import { afterEach, expect, test, vi } from "vitest";

import en from "@/messages/en";
import fa from "@/messages/fa";

import { InboxPage } from "./inbox-page";

vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams() }));
vi.mock("@/i18n/navigation", () => ({ Link: ({ children }: { children: ReactNode }) => children }));
vi.mock("@/components/shell/session-context", () => ({
  useSession: () => ({ user: { sub: "recruiter" }, atLeast: () => true }),
}));
vi.mock("@/components/page-header", () => ({ PageHeader: () => null }));
vi.mock("@/lib/members", () => ({
  useMembers: () => ({ data: [] }),
  useMemberName: () => () => null,
}));
vi.mock("@resana/ui/toast", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
vi.mock("@/components/date-field", () => {
  type Props = {
    id: string;
    value: string;
    min: string;
    onChange: (value: string) => void;
  };
  function DateField({ onChange, ...input }: Props) {
    return <input {...input} onChange={(event) => onChange(event.target.value)} />;
  }
  return { DateField };
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

function inbox(locale: "en" | "fa") {
  const replies = ["Mina", "Dara"].map((name) => ({
    id: name.toLowerCase(),
    display_name: name,
    reply_class: "other",
    channel: "email",
    confidence: 0.8,
    received_at: "2027-01-01T17:00:00Z",
    body: "Follow up soon",
  }));
  const writes: { path: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn<typeof fetch>().mockImplementation(async (input, init) => {
      const path = new URL(String(input), "https://app.test").pathname;
      if (path === "/api/v1/inbox") return Response.json({ items: replies });
      if (init?.method === "POST") {
        writes.push({ path, body: JSON.parse(String(init.body)) });
        return Response.json({});
      }
      const reply = replies.find((r) => path === `/api/v1/inbox/${r.id}`);
      if (!reply) throw new Error("Unexpected inbox request");
      return Response.json({
        ...reply,
        body: `Thread for ${reply.display_name}`,
        outbound: [{ step: null, status: "sent", at: "2027-01-01T16:00:00Z" }],
      });
    }),
  );
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
  const messages = locale === "en" ? en : fa;
  render(
    <QueryClientProvider client={new QueryClient()}>
      <NextIntlClientProvider locale={locale} timeZone="Asia/Tehran" messages={messages}>
        <InboxPage />
      </NextIntlClientProvider>
    </QueryClientProvider>,
  );
  async function select(name: string) {
    fireEvent.click(await screen.findByRole("button", { name: new RegExp(name) }));
    await screen.findByText(`Thread for ${name}`);
    return screen.getByLabelText<HTMLInputElement>(messages.inbox.snoozeUntil);
  }
  return { select, writes, labels: messages.inbox };
}

test.each(["en", "fa"] as const)("a different reply gets its own snooze in %s", async (locale) => {
  const { select, writes, labels } = inbox(locale);
  const first = await select("Mina");
  fireEvent.change(first, { target: { value: "2027-04-12" } });
  expect(first.value).toBe("2027-04-12");
  const second = await select("Dara");
  expect(second.value).toBe("");
  const group = screen.getByRole("group", { name: labels.reclassify });
  fireEvent.click(within(group).getByRole("button", { name: labels.class.not_now }));
  await waitFor(() =>
    expect(writes).toEqual([
      {
        path: "/api/v1/inbox/dara/classify",
        body: { reply_class: "not_now", snooze_until: null },
      },
    ]),
  );
});

test("a direct message has no sequence step and the date starts at Tehran midnight", async () => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2027-01-01T21:05:00Z"));
  const { select, labels } = inbox("en");
  const date = await select("Mina");
  expect(date.min).toBe("2027-01-02");
  const sent = screen.getByText(labels.messageStatus.sent).closest("li");
  expect(sent?.textContent).toContain(labels.direct);
});
