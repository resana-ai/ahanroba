import { expect, test } from "vitest";

import { campaignFilters } from "./filters";

test("campaign links keep the job terms, goal and lifecycle without sharing cursors or people", () => {
  const selected = new URLSearchParams({
    q: "  کارشناس Cloud ۲  ",
    goal: "re_permission",
    status: "pending_approval",
    cursor: "previous",
    selected: "not-a-filter",
    org: "not-a-filter",
  });
  expect(campaignFilters(selected)).toEqual({
    q: "کارشناس Cloud ۲",
    goal: "re_permission",
    status: "pending_approval",
  });
});

test("only named statuses and goals are sent to the campaign endpoint", () => {
  expect(campaignFilters(new URLSearchParams("status=all&goal=foreign&q=++"))).toEqual({
    q: "",
    status: "",
    goal: "",
  });
  expect(campaignFilters(new URLSearchParams({ q: "س".repeat(101) })).q).toHaveLength(100);
});
