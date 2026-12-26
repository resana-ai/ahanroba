import { fireEvent, render, screen, within } from "@testing-library/react";
import { CopilotDock } from "@resana/ui/ai";
import { useState } from "react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, beforeAll, expect, test, vi } from "vitest";

import en from "@/messages/en";
import fa from "@/messages/fa";

import { CommandPalette } from "./command-palette";
import { SessionProvider } from "./session-context";

const push = vi.fn();
let pathname = "/";
vi.mock("@/i18n/navigation", () => ({ useRouter: () => ({ push }), usePathname: () => pathname }));

const CORE = "http://core.localhost:8080/copilot";

beforeAll(() => {
  globalThis.ResizeObserver ??= class {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
  Element.prototype.scrollIntoView ??= () => {};
});

afterEach(() => {
  vi.restoreAllMocks();
  push.mockReset();
});

function show(locale: "en" | "fa", copilotUrl: string | null, role = "recruiter") {
  const close = vi.fn();
  function Menu() {
    const [open, setOpen] = useState(true);
    return (
      <>
        <CommandPalette
          open={open}
          onOpenChange={(next) => {
            close(next);
            setOpen(next);
          }}
          copilotUrl={copilotUrl}
        />
        {copilotUrl && (
          <CopilotDock
            product="ahanroba"
            productName="Ahanroba"
            locale={locale}
            owner="test"
            fullHref={copilotUrl}
            pathname={pathname}
            suggestions={[]}
          />
        )}
      </>
    );
  }
  render(
    <NextIntlClientProvider locale={locale} messages={locale === "fa" ? fa : en}>
      <SessionProvider
        value={{
          user: {
            sub: "usr_fixture",
            name: "Test",
            name_en: "Test",
            email: "",
            title: "",
            ops: false,
            orgs: [],
          },
          org: { id: "org_fixture", name: "Test", name_en: "Test", role },
        }}
      >
        <Menu />
      </SessionProvider>
    </NextIntlClientProvider>,
  );
  return close;
}

test("a viewer cannot open recruiter searches through the palette", () => {
  const close = show("en", null, "viewer");
  const input = screen.getByRole("combobox");
  fireEvent.change(input, { target: { value: "a private query" } });
  fireEvent.keyDown(input, { key: "Enter" });
  expect(push).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Close search" }));
  expect(close).toHaveBeenCalledWith(false);
});

test("on its own, the menu jumps to pages and never mentions the copilot", () => {
  const close = show("en", null);
  expect(screen.queryByText("Ask Resana Copilot")).toBeNull();
  fireEvent.click(screen.getByRole("option", { name: "Talent bank" }));
  expect(push).toHaveBeenCalledWith("/talent");
  expect(close).toHaveBeenCalledWith(false);
});

test("a suggested question opens a local draft for review without sending", async () => {
  const open = vi.spyOn(window, "open").mockImplementation(() => null);
  const network = vi.spyOn(globalThis, "fetch");
  const close = show("en", CORE);
  const group = screen.getByRole("group", { name: "Ask Resana Copilot" });
  const first = within(group).getAllByRole("option")[0] as HTMLElement;
  const question = first.textContent ?? "";
  expect(question.length).toBeGreaterThan(3);
  fireEvent.click(first);
  expect(await screen.findByDisplayValue(question)).toBeTruthy();
  expect(open).not.toHaveBeenCalled();
  expect(network).not.toHaveBeenCalled();
  expect(close).toHaveBeenCalledWith(false);
});

test("a typed Persian question stays editable, out of URLs and unsent", async () => {
  const open = vi.spyOn(window, "open").mockImplementation(() => null);
  const network = vi.spyOn(globalThis, "fetch");
  show("fa", CORE);
  fireEvent.change(screen.getByRole("combobox"), { target: { value: "برنامه‌نویس Go" } });
  expect(screen.getByRole("option", { name: /جست‌وجوی «برنامه‌نویس Go» در بانک/ })).toBeTruthy();
  const group = screen.getByRole("group", { name: "از دستیار رسانا بپرسید" });
  const options = within(group).getAllByRole("option");
  expect(options).toHaveLength(1);
  fireEvent.click(options[0] as HTMLElement);
  expect(await screen.findByDisplayValue("برنامه‌نویس Go")).toBeTruthy();
  const handoff = within(await screen.findByRole("complementary")).getByRole("link");
  expect(handoff.getAttribute("href")).toBe(CORE);
  expect(handoff.getAttribute("rel")).toBe("noopener noreferrer");
  expect(handoff.getAttribute("target")).toBe("_blank");
  expect(open).not.toHaveBeenCalled();
  expect(network).not.toHaveBeenCalled();
  expect(push).not.toHaveBeenCalled();
});

test("the questions offered fit the page the person is on", () => {
  pathname = "/pools";
  show("en", CORE);
  expect(screen.getByText("Which pools have gone quiet in the last 30 days?")).toBeTruthy();
  pathname = "/";
});
