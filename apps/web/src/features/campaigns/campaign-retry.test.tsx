import { act, fireEvent, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, expect, test, vi } from "vitest";

import { ApiError, getJson } from "@/lib/api/client";
import en from "@/messages/en";
import fa from "@/messages/fa";
import { CampaignRetry } from "./campaign-retry";

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

test.each(["en", "fa"])("respects Retry-After and reopens a manual retry in %s", async (locale) => {
  vi.useFakeTimers({ toFake: ["Date", "setTimeout", "clearTimeout"] });
  const response = new Response(JSON.stringify({ title: "Private diagnostic" }), {
    status: 429,
    headers: { "Retry-After": "3" },
  });
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => response),
  );
  const error = await getJson("/v1/campaigns").catch((e: unknown) => e);
  expect(error).toBeInstanceOf(ApiError);
  const retry = vi.fn();
  const messages = locale === "en" ? en : fa;
  render(
    <NextIntlClientProvider locale={locale} messages={messages}>
      <CampaignRetry error={error} next pending={false} retry={retry} />
    </NextIntlClientProvider>,
  );
  const button = screen.getByRole("button", { name: messages.campaigns.retryPage });
  expect(screen.queryByText("Private diagnostic")).toBeNull();
  act(() => vi.advanceTimersByTime(2999));
  fireEvent.click(button);
  act(() => vi.advanceTimersByTime(1));
  expect(retry).not.toHaveBeenCalled();
  fireEvent.click(button);
  expect(retry).toHaveBeenCalledTimes(1);
  expect(fetch).toHaveBeenCalledTimes(1);
});

test("no automatic retry for an absent or malformed cooldown", async () => {
  const response = new Response("{}", { status: 429, headers: { "Retry-After": "-5" } });
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => response),
  );
  const error = await getJson("/v1/campaigns").catch((e: unknown) => e);
  expect(error).toBeInstanceOf(ApiError);
  expect((error as ApiError).retryAt).toBeUndefined();
});
