import { AiInsight, CopilotDock, askCopilot, briefPage } from "@resana/ui/ai";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

type Call = { url: string; body: Record<string, unknown> | null };

function mockFetch(answer: () => { status: number; body: unknown }) {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      calls.push({
        url: String(input),
        body:
          typeof init?.body === "string"
            ? (JSON.parse(init.body) as Record<string, unknown>)
            : null,
      });
      const { status, body } = answer();
      return new Response(JSON.stringify(body), { status });
    }),
  );
  return calls;
}

function page() {
  return render(
    <>
      <main>
        <h1>Talent</h1>
        <p>Four people match the search for a Go developer.</p>
      </main>
      <CopilotDock
        product="ahanroba"
        productName="Ahanroba"
        locale="en"
        pathname="/talent"
        mode="page"
        launcher="always"
        endpoint="/api/v1/ai"
      />
    </>,
  );
}

beforeEach(() => {
  sessionStorage.clear();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

test("the dock answers from the page through Ahanroba's own API", async () => {
  const calls = mockFetch(() => ({
    status: 200,
    body: {
      headline: "Four people match.",
      points: [{ text: "Two are in Tehran" }],
      source: "model",
    },
  }));
  page();
  const panel = screen.getByRole("complementary", { hidden: true });
  expect(panel.getAttribute("data-open")).toBe("false");
  act(() => askCopilot("How many people match?"));
  expect(panel.getAttribute("data-open")).toBe("true");
  expect(await screen.findByText("Four people match.")).toBeTruthy();
  expect(screen.getByText("Answers from this page of Ahanroba")).toBeTruthy();
  expect(calls).toHaveLength(1);
  expect(calls[0]?.url).toBe("/api/v1/ai/assist");
  expect(calls[0]?.body?.task).toBe("explain");
  expect(calls[0]?.body?.instruction).toBe("How many people match?");
  expect(String((calls[0]?.body?.context as { page_text: string }).page_text)).toContain(
    "Four people match",
  );
});

test("the launcher is there on a desktop too, and a brief sums the page up", async () => {
  const calls = mockFetch(() => ({
    status: 200,
    body: { headline: "A search for Go developers.", points: [], source: "model" },
  }));
  page();
  const launcher = screen.getByRole("button", { name: "Resana Copilot" });
  expect(launcher.hasAttribute("data-always")).toBe(true);
  fireEvent.click(launcher);
  act(() => briefPage());
  expect(await screen.findByText("A search for Go developers.")).toBeTruthy();
  expect(screen.getByText("This page, in brief")).toBeTruthy();
  expect(calls[0]?.body?.task).toBe("summarize");
});

test("an AI read stays out of the way when the API has no AI", async () => {
  mockFetch(() => ({ status: 404, body: {} }));
  const { container } = render(
    <AiInsight
      endpoint="/api/v1/ai"
      product="ahanroba"
      surface="home"
      locale="en"
      context={{ records_in_the_bank: 120 }}
    />,
  );
  await waitFor(() => expect(container.childElementCount).toBe(0));
});
