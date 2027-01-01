import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";
import { beforeAll, expect, test, vi } from "vitest";

import en from "@/messages/en";
import fa from "@/messages/fa";

import { PoolsPage } from "./pools-page";

const submit = vi.hoisted(() => vi.fn());
vi.mock("@/components/product-scene", () => ({
  CollectionIntro: ({ children }: { children: ReactNode }) => children,
  CollectionReview: () => null,
}));
vi.mock("@/components/page-header", () => ({
  PageHeader: ({ actions }: { actions: ReactNode }) => actions,
}));
vi.mock("@/components/shell/session-context", () => ({
  useSession: () => ({ user: { sub: "owner" }, org: null, atLeast: () => true }),
}));
vi.mock("@/components/talent/add-to-pool", () => ({ usePools: () => ({ data: [] }) }));
vi.mock("@/i18n/navigation", () => ({ useRouter: () => ({ push: vi.fn() }), Link: "a" }));
vi.mock("@/lib/api/client", () => ({ api: {}, sendJson: vi.fn() }));
vi.mock("@/lib/use-api", () => ({ useAction: () => ({ mutate: submit, isPending: false }) }));
vi.mock("./stages", () => ({ STAGES: [], StageSummary: () => null }));

beforeAll(() => {
  globalThis.ResizeObserver ??= class {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
});

test.each(["en", "fa"] as const)(
  "dismissal returns focus to the exact New pool button in %s",
  async (locale) => {
    const messages = locale === "fa" ? fa : en;
    render(
      <QueryClientProvider client={new QueryClient()}>
        <NextIntlClientProvider locale={locale} messages={messages}>
          <PoolsPage />
        </NextIntlClientProvider>
      </QueryClientProvider>,
    );
    const launchers = screen.getAllByRole("button", { name: messages.pools.new });
    expect(launchers).toHaveLength(2);
    for (const [index, button] of launchers.entries()) {
      button.focus();
      fireEvent.click(button);
      const dialog = await screen.findByRole("dialog", { name: messages.pools.new });
      const field = within(dialog).getByPlaceholderText(messages.pools.namePlaceholder);
      field.focus();
      fireEvent.change(field, { target: { value: "Temporary list" } });
      if (index === 0) fireEvent.keyDown(field, { key: "Escape" });
      else fireEvent.click(within(dialog).getByRole("button", { name: messages.common.cancel }));
      await waitFor(() => {
        expect(screen.queryByRole("dialog")).toBeNull();
        expect(document.activeElement).toBe(button);
      });
    }
    expect(submit).not.toHaveBeenCalled();
  },
);
