type Aggregate = { total?: number | null; items: unknown[] };

export function fullCount(page?: Aggregate): number {
  const value = page?.total;
  if (
    !page ||
    page.items.length ||
    typeof value !== "number" ||
    !Number.isSafeInteger(value) ||
    value < 0
  ) {
    throw new Error("A complete filtered count is unavailable");
  }
  return value;
}

export const interestedCount = { class: "interested", handled: false, count_only: true } as const;
export const runningCount = { status: "running", count_only: true } as const;
