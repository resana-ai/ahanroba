export const CAMPAIGN_STATES = [
  "draft",
  "pending_approval",
  "running",
  "paused",
  "completed",
  "cancelled",
] as const;

export const CAMPAIGN_GOALS = ["outreach", "nurture", "re_permission"] as const;

export function campaignFilters(params: Pick<URLSearchParams, "get">) {
  return {
    q: Array.from((params.get("q") ?? "").trim())
      .slice(0, 100)
      .join(""),
    status: CAMPAIGN_STATES.find((state) => state === params.get("status")) ?? "",
    goal: CAMPAIGN_GOALS.find((goal) => goal === params.get("goal")) ?? "",
  };
}
