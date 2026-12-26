import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, expect, test, vi } from "vitest";

import en from "@/messages/en";
import fa from "@/messages/fa";
import { MissionRecovery, recoveryInterval } from "./mission-recovery";

afterEach(cleanup);

test("only a paused mission marked for automatic recovery polls", () => {
  expect(recoveryInterval()).toBe(false);
  expect(recoveryInterval({ status: "paused" })).toBe(false);
  expect(recoveryInterval({ status: "paused", retry_mode: "review" })).toBe(false);
  for (const retry_mode of ["plan", "run"] as const) {
    expect(recoveryInterval({ status: "paused", retry_mode })).toBe(60_000);
    for (const status of ["draft", "running", "brief_pending", "cancelled", "completed"]) {
      expect(recoveryInterval({ status, retry_mode })).toBe(false);
    }
  }
});

test.each(["en", "fa"] as const)("pause guidance uses the saved decision in %s", (locale) => {
  const messages = locale === "en" ? en : fa;
  const t = messages.missions.recovery;
  const check = vi.fn();
  const cases = [
    ["plan", "ai_unavailable", t.plan],
    ["run", "core_error_503", t.run],
    ["review", "ai_unavailable", t.review],
    ["review", "core_error_403", t.permissions],
    ["review", "core_error_422", t.validation],
    ["review", "manual", t.review],
    [null, "core_error_503", t.unknown],
  ] as const;
  for (const [mode, reason, expected] of cases) {
    const banner = (checking: boolean) => (
      <NextIntlClientProvider locale={locale} messages={messages}>
        <MissionRecovery
          mode={mode}
          reason={reason}
          checking={checking}
          failed={!checking}
          onCheck={check}
        />
      </NextIntlClientProvider>
    );
    const { unmount, rerender } = render(banner(true));
    expect(screen.getByRole("status").textContent).toContain(expected);
    expect(screen.queryByText(reason)).toBeNull();
    const button = screen.getByRole("button", { name: t.check });
    fireEvent.click(button);
    expect(check).not.toHaveBeenCalled();
    rerender(banner(false));
    expect(screen.getByRole("status").textContent).toContain(t.failed);
    fireEvent.click(button);
    expect(check).toHaveBeenCalledTimes(1);
    expect(button.getAttribute("type")).toBe("button");
    check.mockClear();
    unmount();
  }
});
