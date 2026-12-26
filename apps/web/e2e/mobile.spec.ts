import { expect, test } from "@playwright/test";

import { expectAccessible, signIn, signUp, unique } from "./helpers";

test("mobile navigation, inbox, tasks and approvals work on a phone", async ({ page }) => {
  await signUp(page, { name: "Parisa Amini", org: `Agency ${unique("m")}` });
  await signIn(page);
  await page.getByRole("button", { name: "Open menu" }).click();
  await page.getByRole("link", { name: "Tasks", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Tasks");
  await expectAccessible(page);
  await page.goto("/inbox");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Reply inbox");
  await page.goto("/approvals");
  await expect(page.getByText("Nothing is waiting for approval")).toBeVisible();
  await expectAccessible(page);
  await page.goto("/fa/tasks");
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("تسک‌ها");
  await expectAccessible(page);
});
