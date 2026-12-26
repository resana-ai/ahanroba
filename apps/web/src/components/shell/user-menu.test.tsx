import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, beforeAll, expect, test, vi } from "vitest";

import en from "@/messages/en";
import fa from "@/messages/fa";

import { ThemeProvider } from "../providers/theme";
import { SessionProvider } from "./session-context";
import { switchOrganization } from "./switch-organization";
import { UserMenu } from "./user-menu";

vi.mock("@/i18n/navigation", () => ({
  useRouter: () => ({ replace: vi.fn() }),
  usePathname: () => "/talent/prior-record",
}));

beforeAll(() => {
  globalThis.ResizeObserver ??= class {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
  Element.prototype.scrollIntoView ??= () => {};
});
afterEach(() => vi.unstubAllGlobals());

test.each([
  ["fa", "/fa"],
  ["en", "/"],
] as const)("a confirmed switch goes home in %s", async (locale, home) => {
  const post = vi.fn(async () => Response.json({ ok: true }));
  vi.stubGlobal("fetch", post);
  expect(await switchOrganization("second", locale)).toBe(home);
  expect(post).toHaveBeenCalledOnce();
  expect(post).toHaveBeenCalledWith(
    "/bff/org",
    expect.objectContaining({
      method: "POST",
      body: JSON.stringify({ orgId: "second" }),
    }),
  );
});

test.each(["offline", "bad-body", "rejected"])(
  "no new destination when the result is %s",
  async (failure) => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        if (failure === "offline") throw new TypeError("offline");
        if (failure === "bad-body") return new Response("unconfirmed");
        return Response.json({ ok: true }, { status: 403 });
      }),
    );
    expect(await switchOrganization("second", "fa")).toBeNull();
  },
);

test.each(["en", "fa"] as const)(
  "switching organizations warns about drafts in %s before posting",
  async (locale) => {
    const post = vi.fn(async () => Response.json({ error: "forbidden" }, { status: 403 }));
    vi.stubGlobal("fetch", post);
    const current = { id: "first", name: "یک", name_en: "First", role: "owner" };
    const destination = { id: "second", name: "دو", name_en: "Second", role: "viewer" };
    const messages = locale === "fa" ? fa : en;
    const name = locale === "fa" ? destination.name : destination.name_en;
    const user = {
      sub: "usr_test",
      name: "Sam",
      name_en: "Sam",
      email: "",
      title: "",
      ops: false,
      orgs: [current, destination],
    };
    render(
      <NextIntlClientProvider locale={locale} messages={messages}>
        <ThemeProvider>
          <SessionProvider value={{ user, org: current }}>
            <input aria-label="Draft" defaultValue="Unsaved text" />
            <UserMenu />
          </SessionProvider>
        </ThemeProvider>
      </NextIntlClientProvider>,
    );
    const trigger = screen.getByRole("button", { name: "Sam" });
    const open = async () => {
      trigger.focus();
      fireEvent.keyDown(trigger, { key: "Enter" });
      fireEvent.click(await screen.findByRole("menuitem", { name }));
      const dialog = await screen.findByRole("dialog", { name: messages.shell.switchOrg });
      expect(dialog.textContent).toContain(messages.shell.switchOrgWarning.replace("{name}", name));
      return within(dialog);
    };
    const first = await open();
    fireEvent.click(first.getByRole("button", { name: messages.common.cancel }));
    await waitFor(() => expect(document.activeElement).toBe(trigger));
    expect(post).not.toHaveBeenCalled();
    const second = await open();
    fireEvent.click(second.getByRole("button", { name: messages.shell.switchOrg }));
    expect((await second.findByRole("alert")).textContent).toBe(messages.shell.switchOrgFailed);
    expect(post).toHaveBeenCalledOnce();
    fireEvent.click(second.getByRole("button", { name: messages.common.cancel }));
    await waitFor(() => expect(document.activeElement).toBe(trigger));
    expect(screen.getByDisplayValue("Unsaved text")).toBeTruthy();
  },
);
