import { expect, test } from "@playwright/test";

import { expectAccessible, signIn, signUp, unique } from "./helpers";

test("import a spreadsheet: provenance, AI column mapping with sensitive columns locked, commit", async ({
  page,
}) => {
  await signUp(page, { name: "Negar Karimi", org: `Agency ${unique("imp")}` });
  await signIn(page);
  await page.goto("/imports/new");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("New batch");
  await page.getByLabel("Batch name").fill("Applicants spreadsheet");
  await page.getByLabel("Source description").fill("Careers page application form");
  await page.getByRole("checkbox").first().check();
  const tag = unique("x");
  const csv = [
    "Full name,Email,City,Skills,Gender",
    `Niloufar Hosseini,niloufar.${tag}@mail.test,Tehran,Python Django,Female`,
    `Kaveh Salehi,kaveh.${tag}@mail.test,Isfahan,Go Kubernetes,Male`,
  ].join("\n");
  await page.locator("#imp-files").setInputFiles({
    name: "applicants.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(csv, "utf-8"),
  });
  await expect(page.getByText("applicants.csv")).toBeVisible();
  await expectAccessible(page);
  await page.getByRole("button", { name: "Start upload" }).click();
  await page.waitForURL(/\/imports\/imp_/, { timeout: 120_000 });
  await expect(page.getByText("Column mapping").first()).toBeVisible({ timeout: 120_000 });
  await expect(page.getByText("Not imported")).toBeVisible();
  await expectAccessible(page);
  await page.getByRole("button", { name: "Confirm mapping and continue" }).click();
  await expect(page.getByRole("button", { name: "Commit to the bank" })).toBeVisible({
    timeout: 120_000,
  });
  await page.getByRole("button", { name: "Commit to the bank" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Commit to the bank" }).click();
  await expect(page.getByText("Committed").first()).toBeVisible({ timeout: 120_000 });
  await page.getByRole("link", { name: "Open talent bank" }).click();
  await expect(page.getByRole("link", { name: "Niloufar Hosseini" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Kaveh Salehi" })).toBeVisible();
});

test("campaign from draft to approval to delivery", async ({ page }) => {
  await signUp(page, { name: "Sara Ahmadi", org: `Agency ${unique("cmp")}` });
  await signIn(page);
  await page.goto("/settings/limits");
  for (const [field, value] of [
    ["From: Hour", "00"],
    ["From: Minute", "00"],
    ["To: Hour", "23"],
    ["To: Minute", "55"],
  ] as const) {
    const control = page.getByRole("combobox", { name: field, exact: true });
    await control.selectOption(value);
    await expect(control).toHaveValue(value);
  }
  await page.getByLabel("No sending on Fridays").click();
  await page.getByLabel("No sending on public holidays").click();
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("Saved").first()).toBeVisible();

  await page.goto("/talent");
  await page.getByRole("button", { name: "Add manually" }).click();
  await page.getByLabel("Name (Latin)").fill("Maryam Nouri");
  await page.getByLabel("Headline", { exact: true }).fill("DevOps engineer");
  await page.getByLabel("Email").fill(`${unique("maryam")}@candidate.test`);
  await page.getByLabel("Evidence", { exact: false }).first().fill("careers-inbox/1404-06");
  await page.getByRole("button", { name: "Save" }).click();
  await page.waitForURL(/\/talent\/tal_/);
  await page.getByRole("button", { name: "Add to pool" }).first().click();
  const pool = `DevOps ${unique("p")}`;
  await page.getByLabel("New pool name").fill(pool);
  await page.getByRole("button", { name: "Create and add" }).click();
  await expect(page.getByText("1 person added")).toBeVisible();

  await page.goto("/campaigns/new");
  await page.getByLabel("Campaign name").fill("DevOps hiring");
  await page.getByRole("button", { name: "Next" }).click();
  await page.getByRole("radio", { name: new RegExp(pool) }).click();
  await page.getByRole("button", { name: "Next" }).click();
  await page.getByRole("button", { name: "Create draft" }).click();
  await page.waitForURL(/\/campaigns\/cmp_/);
  await page.getByRole("tab", { name: "Audience & preview" }).click();
  await expect(page.getByText("Message check passed")).toBeVisible({ timeout: 120_000 });
  await expect(page.getByRole("region", { name: /Maryam/ })).toBeVisible();
  await expectAccessible(page);
  await page.getByRole("button", { name: "Send for approval" }).first().click();
  await page.getByLabel("Note for the approver").fill("First contact with the DevOps team");
  await page.getByRole("dialog").getByRole("button", { name: "Send for approval" }).click();
  await expect(page.getByRole("link", { name: "Awaiting approval" })).toBeVisible();

  await page.goto("/approvals");
  await expect(page.getByText("“First contact with the DevOps team”")).toBeVisible();
  await expectAccessible(page);
  const clock = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Tehran",
    hourCycle: "h23",
    hour: "2-digit",
    minute: "2-digit",
  });
  if (clock.format() >= "23:53") {
    const untilNextWindow = 8 * 60_000;
    test.setTimeout(test.info().timeout + untilNextWindow);
    await expect
      .poll(() => clock.format() < "23:53", { timeout: untilNextWindow, intervals: [3000] })
      .toBe(true);
  }
  await page.getByRole("button", { name: "Approve and launch" }).click();
  await expect(page.getByText("Decision recorded")).toBeVisible();
  await page.goto("/campaigns");
  await page.getByRole("link", { name: /DevOps hiring/ }).click();
  await expect(page.getByText("Running", { exact: true }).first()).toBeVisible({
    timeout: 60_000,
  });
  await page.getByRole("tab", { name: "Stats" }).click();
  await expect(async () => {
    await page.reload();
    await page.getByRole("tab", { name: "Stats" }).click();
    await expect(page.getByText("Sent", { exact: true }).first()).toBeVisible();
    await expect(page.getByText("Step 1").first()).toBeVisible();
  }).toPass({ timeout: 120_000 });
});
