import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { StrictMode } from "react";
import { afterEach, beforeAll, beforeEach, expect, test, vi } from "vitest";

import en from "@/messages/en";
import fa from "@/messages/fa";
import { SearchPage } from "./search-page";

const route = vi.hoisted(() => ({ params: "", replace: vi.fn(), recruiter: true }));
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams(route.params) }));
vi.mock("@/i18n/navigation", () => ({
  Link: "a",
  useRouter: () => ({ replace: route.replace }),
  usePathname: () => "/search",
}));
vi.mock("@/components/shell/session-context", () => ({
  useSession: () => ({ atLeast: () => route.recruiter }),
}));
vi.mock("@resana/ui/feedback", () => ({
  EmptyState: ({ title }: { title: string }) => <h3>{title}</h3>,
  Skeleton: () => null,
}));

beforeAll(() => {
  globalThis.ResizeObserver ??= class {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
});

const searches = [
  { id: "ss_one", name: "Go team", query_text: "developers", scope: "own" },
  { id: "ss_two", name: "Skills only", query_text: "", scope: "network" },
].map((s) => ({ ...s, filters: { skills: ["Go"] }, alert: "none" }));

type Search = { query: string; filters?: object; scope: string; use_parsed: boolean };
const posts: Search[] = [];
let finishPage: (response: Response) => void;

beforeEach(() => {
  route.replace.mockClear();
  route.recruiter = true;
  posts.length = 0;
  vi.stubGlobal("fetch", async (href: string, options: RequestInit) => {
    if (href === "/api/v1/search/first?cursor=page2") {
      return new Promise<Response>((resolve) => {
        finishPage = resolve;
      });
    }
    if (href !== "/api/v1/search") throw new Error("Unexpected request");
    const body = JSON.parse(String(options.body)) as Search;
    posts.push(body);
    const first = posts.length === 1;
    return Response.json({
      search_id: first ? "first" : "second",
      parsed_filters: body.filters ?? {},
      own: body.scope === "network" ? null : { total: 0, items: [] },
      network: body.scope === "own" ? null : { total: 0, items: [] },
      next_cursor: first ? "page2" : null,
    });
  });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

function page(locale: "en" | "fa" = "en") {
  const client = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } });
  client.setQueryData(["saved-searches"], searches);
  const content = () => (
    <StrictMode>
      <QueryClientProvider client={client}>
        <NextIntlClientProvider locale={locale} messages={locale === "fa" ? fa : en}>
          <SearchPage />
        </NextIntlClientProvider>
      </QueryClientProvider>
    </StrictMode>
  );
  const { rerender } = render(content());
  return () => rerender(content());
}

test("choosing a saved search keeps its ID and runs once after navigation", async () => {
  route.params = "";
  const navigate = page();
  fireEvent.click(screen.getByRole("button", { name: /Saved searches/ }));
  fireEvent.click(await screen.findByRole("button", { name: /^Go team/ }));
  expect(route.replace).toHaveBeenCalledWith("/search?saved=ss_one");
  route.params = "saved=ss_one";
  navigate();
  await screen.findByText(en.search.noOwn);
  expect(posts).toEqual([
    {
      query: "developers",
      filters: { skills: ["Go"] },
      scope: "own",
      use_parsed: false,
      limit: 20,
    },
  ]);
  expect(route.replace).toHaveBeenCalledTimes(1);
  expect((screen.getByRole("textbox") as HTMLInputElement).value).toBe("developers");
});

test.each([true, false])("opens a filters-only search as recruiter %s", async (allowed) => {
  route.params = "saved=ss_two";
  route.recruiter = allowed;
  page("fa");
  await screen.findByText(allowed ? fa.search.noNetwork : fa.search.noOwn);
  expect(posts).toEqual([
    {
      query: "",
      filters: { skills: ["Go"] },
      scope: allowed ? "network" : "own",
      use_parsed: false,
      limit: 20,
    },
  ]);
  expect(route.replace).not.toHaveBeenCalled();
});

test("late pagination cannot restore a cursor after correcting saved filters", async () => {
  route.params = "saved=ss_one";
  page();
  fireEvent.click(await screen.findByRole("button", { name: en.search.more }));
  await waitFor(() => expect(finishPage).toBeTypeOf("function"));
  fireEvent.click(screen.getByRole("button", { name: "Remove filter Go" }));
  await waitFor(() => expect(posts).toHaveLength(2));
  await screen.findByText(en.search.noFilters);
  expect(posts[1]).toMatchObject({ scope: "own", use_parsed: false, filters: { skills: [] } });
  await act(async () => {
    finishPage(Response.json({ search_id: "first", next_cursor: "old-page3" }));
  });
  expect(screen.queryByRole("button", { name: en.search.more })).toBeNull();
  expect(posts).toHaveLength(2);
});
