import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, expect, it, vi } from "vitest";

import { QueueSearch, useQueueSearch } from "./queue-search";

vi.mock("@/components/shell/session-context", () => ({
  useSession: () => ({ user: { sub: "self" }, org: { id: "org1" } }),
}));

afterEach(() => vi.unstubAllGlobals());

type Queue = Parameters<typeof useQueueSearch>[0];
function Review({ queue }: { queue: Queue }) {
  const list = useQueueSearch<string>(queue);
  return (
    <>
      <QueueSearch list={list} placeholder="Name" />
      {list.items.map((item) => (
        <p key={item}>{item}</p>
      ))}
    </>
  );
}

function show(queue: Queue, locale = "en") {
  render(
    <NextIntlClientProvider locale={locale} timeZone="Asia/Tehran" messages={{}}>
      <QueryClientProvider client={new QueryClient()}>
        <Review queue={queue} />
      </QueryClientProvider>
    </NextIntlClientProvider>,
  );
}

it.each(["unknown", "retention", "dsr"] as const)(
  "pages %s without putting a private term in a URL",
  async (queue) => {
    const rows = Array.from({ length: 211 }, (_, i) => "Review " + i);
    const send = vi.fn(async (path: string, init: RequestInit) => {
      expect(path).toBe("/api/v1/compliance/queue/search");
      expect(init.method).toBe("POST");
      const body = JSON.parse(String(init.body));
      expect(body.queue).toBe(queue);
      const visible = rows.filter((r) => r.includes(body.q));
      return Response.json(visible.slice(body.offset, body.offset + body.limit));
    });
    vi.stubGlobal("fetch", send);
    show(queue);
    await screen.findByText("Review 24");
    expect(screen.queryByText("Review 25")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Next results" }));
    await screen.findByText("Review 25");
    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "Review 210" } });
    fireEvent.click(screen.getByRole("button", { name: "Search all pages" }));
    await screen.findByText("Review 210");
    expect(screen.queryByRole("button", { name: "Previous results" })).toBeNull();
    expect(screen.queryByText("Review 25")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Clear search" }));
    await screen.findByText("Review 0");
    expect(send).toHaveBeenCalledTimes(4);
  },
);

it.each(["late", "today", "renew", "blocked"] as const)(
  "uses and discards %s cursors correctly",
  async (queue) => {
    const send = vi.fn(async (path: string, init: RequestInit) => {
      expect(path).toBe("/api/v1/follow-ups/search");
      const { cursor, q } = JSON.parse(String(init.body));
      if (q) {
        expect(cursor).toBeUndefined();
        return Response.json({ items: ["Search result"] });
      }
      return Response.json(
        cursor ? { items: ["Second"] } : { items: ["First"], next_cursor: "key" },
      );
    });
    vi.stubGlobal("fetch", send);
    show(queue, "fa");
    await screen.findByText("First");
    fireEvent.click(screen.getByRole("button", { name: "صفحهٔ بعد" }));
    await screen.findByText("Second");
    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "کیان" } });
    fireEvent.click(screen.getByRole("button", { name: "جست‌وجو در همهٔ صفحه‌ها" }));
    await screen.findByText("Search result");
    expect(send).toHaveBeenCalledTimes(3);
  },
);

it("offers a retry after an outage instead of claiming the list is empty", async () => {
  const send = vi
    .fn()
    .mockResolvedValueOnce(Response.json({ status: 503 }, { status: 503 }))
    .mockResolvedValueOnce(Response.json(["Recovered"]));
  vi.stubGlobal("fetch", send);
  show("unknown");
  await screen.findByText("Could not load this list");
  expect(screen.queryByText(/No matches/)).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Retry" }));
  await screen.findByText("Recovered");
});
