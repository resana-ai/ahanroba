import { act, renderHook } from "@testing-library/react";
import { expect, test } from "vitest";

import { useDebounced } from "./debounce";

const wait = (ms: number) =>
  act(() => new Promise<void>((resolve) => window.setTimeout(resolve, ms)));

test("only the last value within the delay is published", async () => {
  const { result, rerender } = renderHook(({ value }) => useDebounced(value, 120), {
    initialProps: { value: "j" },
  });
  rerender({ value: "ja" });
  await wait(60);
  rerender({ value: "java" });
  await wait(60);
  expect(result.current).toBe("j");
  await wait(120);
  expect(result.current).toBe("java");
});

test("uses a 300 ms delay by default", async () => {
  const { result, rerender } = renderHook(({ value }) => useDebounced(value), {
    initialProps: { value: 1 },
  });
  rerender({ value: 2 });
  await wait(150);
  expect(result.current).toBe(1);
  await wait(200);
  expect(result.current).toBe(2);
});
