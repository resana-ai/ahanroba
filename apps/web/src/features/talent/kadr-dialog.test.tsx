import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, beforeAll, expect, test, vi } from "vitest";

import en from "@/messages/en";
import fa from "@/messages/fa";

import { KadrDialog } from "./kadr-dialog";

beforeAll(() => {
  globalThis.ResizeObserver ??= class {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
  Element.prototype.scrollIntoView ??= () => {};
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function show(locale: "en" | "fa") {
  const query = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={query}>
      <NextIntlClientProvider locale={locale} messages={locale === "en" ? en : fa}>
        <KadrDialog open talentId="tal_private" onOpenChange={vi.fn()} />
      </NextIntlClientProvider>
    </QueryClientProvider>,
  );
}

test.each(["en", "fa"] as const)(
  "question updates clear a selected handoff and restart paging in %s",
  async (lang) => {
    const { talent, common } = lang === "en" ? en : fa;
    const pages: URLSearchParams[] = [];
    const posts: string[] = [];
    vi.stubGlobal("fetch", async (href: string, options: RequestInit) => {
      if (options?.method === "POST") {
        posts.push(String(options.body));
        return Response.json({ duplicate: false, application_id: "app_one", job_id: "job_two" });
      }
      const url = new URL(href, "http://localhost");
      pages.push(url.searchParams);
      const next = url.searchParams.get("cursor") === "more";
      const exact = url.searchParams.get("q") === "پشتیبانی";
      return Response.json(
        next || exact
          ? {
              items: [{ id: "job_two", title: "پشتیبانی", status: "paused" }],
              next_cursor: null,
            }
          : {
              items: [{ id: "job_one", title: "Support", status: "open" }],
              next_cursor: "more",
            },
      );
    });
    show(lang);
    fireEvent.click(await screen.findByRole("button", { name: common.loadMore }));
    const choice = await screen.findByRole("radio", { name: /پشتیبانی/ });
    fireEvent.click(choice);
    const send = screen.getByRole("button", { name: talent.kadrSend }) as HTMLButtonElement;
    await waitFor(() => expect(send.disabled).toBe(false));
    const field = screen.getByRole("searchbox");
    fireEvent.change(field, { target: { value: "پشتیبانی" } });
    expect(send.disabled).toBe(true);
    expect(screen.queryByRole("radio")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: common.search }));
    const filtered = await screen.findByRole("radio", { name: /پشتیبانی/ });
    expect(screen.queryByRole("radio", { name: "Support" })).toBeNull();
    expect(send.disabled).toBe(true);
    expect(pages).toHaveLength(3);
    expect(pages[1]?.get("cursor")).toBe("more");
    expect(pages[2]?.get("q")).toBe("پشتیبانی");
    expect(pages[2]?.has("cursor")).toBe(false);
    expect(posts).toHaveLength(0);
    fireEvent.click(filtered);
    fireEvent.click(send);
    await waitFor(() => expect(posts).toEqual([JSON.stringify({ job_id: "job_two" })]));
  },
);

test.each([true, false, undefined])(
  "manual task requires explicit workspace permission %s",
  async (allowed) => {
    vi.stubGlobal("fetch", async () =>
      Response.json(
        {
          type: "https://ahanroba.resana.ai/problems/kadr-not-connected",
          title: "Unavailable",
          status: 409,
          manual_handoff: allowed,
        },
        { status: 409 },
      ),
    );
    show("en");
    await screen.findByText(allowed ? en.talent.kadrManual : en.talent.kadrDisabled);
    expect(Boolean(screen.queryByRole("button", { name: en.talent.kadrCreateTask }))).toBe(
      Boolean(allowed),
    );
    expect(screen.queryByRole("button", { name: en.talent.kadrSend })).toBeNull();
  },
);

test("a service outage never enables sending or manual work", async () => {
  vi.stubGlobal("fetch", async () =>
    Response.json({ title: "Unavailable", status: 502 }, { status: 502 }),
  );
  show("fa");
  await screen.findByText(fa.talent.kadrLoadFailed);
  expect(screen.queryByRole("button", { name: fa.talent.kadrCreateTask })).toBeNull();
  expect(
    (screen.getByRole("button", { name: fa.talent.kadrSend }) as HTMLButtonElement).disabled,
  ).toBe(true);
  expect(screen.getByRole("button", { name: fa.common.retry })).toBeTruthy();
});
