import { expect, test } from "vitest";

import { fullCount, interestedCount, runningCount } from "./counts";

test("the dashboard asks only for totals, excluding handled replies", () => {
  expect(interestedCount).toEqual({ class: "interested", handled: false, count_only: true });
  expect(runningCount).toEqual({ status: "running", count_only: true });
  expect(fullCount({ items: [], total: 138 })).toBe(138);
  expect(fullCount({ items: [], total: 0 })).toBe(0);
});

test("a partial result never becomes a zero or an assistant claim", () => {
  for (const page of [
    undefined,
    { items: [] },
    { items: [], total: null },
    { items: [], total: -1 },
    { items: [], total: 1.25 },
    { items: [{ id: "private" }], total: 100 },
  ])
    expect(() => fullCount(page)).toThrow();
});
