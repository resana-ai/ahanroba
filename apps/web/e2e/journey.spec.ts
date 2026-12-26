import { expect, test } from "@playwright/test";

import { expectAccessible, signIn, signUp, unique } from "./helpers";

test("recruiter journey: sign in, add a person, pool them and draft a campaign", async ({
  page,
}) => {
  const org = `Agency ${unique("pw")}`;
  await signUp(page, { name: "Negar Karimi", org });
  await signIn(page);
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(page.locator("html")).toHaveAttribute("dir", "ltr");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Negar");
  await expectAccessible(page);

  await page.goto("/talent");
  await expect(page.getByRole("heading", { name: "Talent bank" })).toBeVisible();
  await expectAccessible(page);
  await page.getByRole("button", { name: "Add manually" }).click();
  await page.getByLabel("Name (Latin)").fill("Ali Rezaei");
  await page.getByLabel("Headline", { exact: true }).fill("Senior backend engineer");
  await page.getByLabel("City").fill("Tehran");
  await page.getByLabel("Email").fill(`${unique("ali")}@candidate.test`);
  await page.getByLabel("Evidence", { exact: false }).first().fill("careers-inbox/1404-07");
  await page.getByRole("button", { name: "Save" }).click();
  await page.waitForURL(/\/talent\/tal_/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Ali Rezaei");
  await expect(page.getByText("Contactable", { exact: true }).first()).toBeVisible();
  await expectAccessible(page);

  await page.getByRole("tab", { name: "Notes" }).click();
  await page
    .getByPlaceholder("What matters about this person?")
    .fill("Good fit for the payments role");
  await page.getByRole("button", { name: "New note" }).click();
  await expect(page.getByText("Good fit for the payments role")).toBeVisible();

  await page.getByRole("button", { name: "Add to pool" }).first().click();
  const pool = `Backend ${unique("p")}`;
  await page.getByLabel("New pool name").fill(pool);
  await page.getByRole("button", { name: "Create and add" }).click();
  await expect(page.getByText("1 person added")).toBeVisible();

  await page.goto("/pools");
  await page.getByRole("link", { name: new RegExp(pool) }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(pool);
  await expect(page.getByRole("link", { name: "Ali Rezaei" })).toBeVisible();
  await expectAccessible(page);

  await page.getByRole("radio", { name: "Board" }).click();
  const fresh = page.getByRole("region", { name: /^New/ });
  await expect(fresh.getByRole("link", { name: "Ali Rezaei" })).toBeVisible();
  await fresh.getByRole("combobox", { name: "Move to stage" }).click();
  await page.getByRole("option", { name: "Interested" }).click();
  const interested = page.getByRole("region", { name: /^Interested/ });
  await expect(interested.getByRole("link", { name: "Ali Rezaei" })).toBeVisible();
  await expect(interested.getByText("Moved by Negar Karimi", { exact: false })).toBeVisible();
  await expect(fresh.getByText("Nobody at this stage")).toBeVisible();
  await expectAccessible(page);
  await page.getByRole("radio", { name: "List" }).click();
  await page.getByRole("radio", { name: /^Interested/ }).click();
  await expect(page.getByRole("link", { name: "Ali Rezaei" })).toBeVisible();
  await page.getByRole("radio", { name: /^Not now/ }).click();
  await expect(page.getByText("Nobody at this stage")).toBeVisible();

  await page.getByRole("link", { name: "Campaign for this pool" }).click();
  await page.getByLabel("Campaign name").fill("Autumn backend hiring");
  await page.getByRole("button", { name: "Next" }).click();
  await expect(page.getByRole("radio", { name: new RegExp(pool) })).toBeChecked();
  await page.getByRole("button", { name: "Next" }).click();
  await expect(page.getByRole("radio", { name: "Organization language" })).toBeChecked();
  await page.getByRole("button", { name: "Create draft" }).click();
  await page.waitForURL(/\/campaigns\/cmp_/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Autumn backend hiring");
  await expect(page.getByText("Draft", { exact: true }).first()).toBeVisible();
  await page.getByRole("tab", { name: "Audience & preview" }).click();
  await expect(page.getByText("Will receive")).toBeVisible();
  await expectAccessible(page);
});

test("English is the unprefixed default, left-to-right and fully translated", async ({ page }) => {
  await signUp(page, { name: "Sara Ahmadi", org: `Agency ${unique("en")}` });
  await signIn(page);
  await expect(page).toHaveURL((url) => !url.pathname.startsWith("/fa"));
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(page.locator("html")).toHaveAttribute("dir", "ltr");
  for (const [path, heading] of [
    ["/talent", "Talent bank"],
    ["/search", "Search"],
    ["/campaigns", "Campaigns"],
    ["/missions", "Missions"],
    ["/imports", "Imports"],
    ["/compliance", "Compliance center"],
    ["/reports", "Reports"],
    ["/settings/team", "Settings"],
  ] as const) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(heading);
    await expect(page.locator("body")).not.toContainText(/[؀-ۿ]{4,}.*[؀-ۿ]{4,}/);
    await expectAccessible(page);
  }
});

test("Persian under /fa is right-to-left with Persian input and digits", async ({ page }) => {
  await signUp(page, { name: "نگار کریمی", org: `آژانس ${unique("fa")}` });
  await signIn(page, "/fa/login");
  await expect(page).toHaveURL(/\/fa(\/|$)/);
  await expect(page.locator("html")).toHaveAttribute("lang", "fa");
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("نگار");
  await expectAccessible(page);

  await page.goto("/fa/talent");
  await expect(page.getByRole("heading", { name: "بانک استعداد" })).toBeVisible();
  await page.getByRole("button", { name: "افزودن دستی" }).click();
  await page.getByLabel("نام فارسی").fill("علی رضایی");
  await page.getByLabel("عنوان شغلی").fill("برنامه‌نویس ارشد بک‌اند");
  await page.getByLabel("شهر").fill("تهران");
  await page.getByLabel("ایمیل").fill(`${unique("ali")}@candidate.test`);
  await page.getByLabel("شاهد", { exact: false }).first().fill("careers-inbox/1404-07");
  await page.getByRole("button", { name: "ذخیره" }).click();
  await page.waitForURL(/\/fa\/talent\/tal_/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("علی رضایی");
  await expectAccessible(page);

  await page.getByRole("button", { name: "افزودن به استخر" }).first().click();
  await page.getByLabel("نام استخر تازه").fill(`بک‌اند ${unique("p")}`);
  await page.getByRole("button", { name: "ساختن و افزودن" }).click();
  await expect(page.getByText("۱ نفر اضافه شد")).toBeVisible();

  for (const [path, heading] of [
    ["/fa/search", "جست‌وجو"],
    ["/fa/campaigns", "کمپین‌ها"],
    ["/fa/compliance", "مرکز انطباق"],
    ["/fa/settings/team", "تنظیمات"],
  ] as const) {
    await page.goto(path);
    await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(heading);
    await expectAccessible(page);
  }
});

test("sensitive searches are refused with an explanation", async ({ page }) => {
  await signUp(page, { name: "Mahtab Rahimi", org: `Agency ${unique("s")}` });
  await signIn(page);
  await page.goto("/search?q=" + encodeURIComponent("female backend developer, single, under 30"));
  const refusal = page.getByRole("alert").filter({ hasText: "This search wasn't run" });
  await expect(refusal).toBeVisible();
  await expect(refusal).toContainText("Gender");
});

test("public preferences link that is invalid offers a fresh link", async ({ page }) => {
  await page.goto("/p/not-a-real-token");
  await expect(page.getByRole("heading", { name: "This link is no longer valid" })).toBeVisible();
  await page.getByRole("link", { name: "Request a new link" }).click();
  await page.getByLabel("Email").fill("someone@example.test");
  await page.getByRole("button", { name: "Send link" }).click();
  await expect(page.getByRole("status")).toContainText("Request received");
  await expectAccessible(page);
});
