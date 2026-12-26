import { expect, test } from "@playwright/test";

import { expectAccessible, signIn, signUp, unique } from "./helpers";

test("templates and sender caps can be edited with optimistic concurrency", async ({ page }) => {
  await signUp(page, { name: "Reza Moradi", org: `Agency ${unique("set")}` });
  await signIn(page);

  await page.goto("/settings/templates");
  await page.getByRole("button", { name: "New template" }).first().click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Name").fill("Backend intro");
  await dialog.getByLabel("Subject").fill("A Go backend role");
  await dialog
    .getByLabel("Body")
    .fill("Hi {{first_name}}, {{provenance}} we have a Go role for you. {{unsubscribe_url}}");
  await dialog.getByRole("button", { name: "Save and check" }).click();
  await expect(dialog).toBeHidden({ timeout: 120_000 });
  await expect(page.getByText("Backend intro")).toBeVisible();
  await expectAccessible(page);

  await page.getByRole("button", { name: "Edit Backend intro" }).click();
  await dialog.getByLabel("Name").fill("Backend intro Go");
  await dialog.getByRole("button", { name: "Save and check" }).click();
  await expect(dialog).toBeHidden({ timeout: 120_000 });
  await expect(page.getByText("Backend intro Go")).toBeVisible();

  await page.goto("/settings/senders");
  await expect(page.getByRole("heading", { name: "No senders yet" })).toBeVisible();
  await page.getByRole("button", { name: "Enable Resana sending domain" }).click();
  const cap = page.getByLabel("Daily cap").first();
  await expect(cap).toBeVisible();
  await cap.fill("120");
  await page.getByRole("button", { name: "Save cap" }).first().click();
  await expect(page.getByText("Sender updated").first()).toBeVisible();
  await page.reload();
  await expect(page.getByLabel("Daily cap").first()).toHaveValue("120");
  await expectAccessible(page);
});

test("the organization language is English by default and can be switched to Persian", async ({
  page,
}) => {
  await signUp(page, { name: "Leila Ghasemi", org: `Agency ${unique("lang")}` });
  await signIn(page);

  await page.goto("/settings/limits");
  const language = page.getByLabel("Language", { exact: true });
  await expect(language).toHaveText("English");
  await language.click();
  await page.getByRole("option", { name: "Persian" }).click();
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("Saved").first()).toBeVisible();
  await page.reload();
  await expect(page.getByLabel("Language", { exact: true })).toHaveText("Persian");
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expectAccessible(page);
});

test("admins add a signed webhook, see its secret once and its delivery log", async ({ page }) => {
  await signUp(page, { name: "Parisa Navabi", org: `Agency ${unique("wh")}` });
  await signIn(page);

  await page.goto("/settings/webhooks");
  await expect(page.getByRole("heading", { name: "No webhooks yet" })).toBeVisible();
  await expectAccessible(page);
  await page.getByLabel("Endpoint URL").fill("http://127.0.0.1:9/hooks/ahanroba");
  await page.getByLabel("Description").fill("ATS sync");
  await page.getByRole("checkbox", { name: "Someone replied to a campaign" }).click();
  await page.getByRole("button", { name: "Add", exact: true }).click();
  const secret = page.getByRole("dialog", { name: "Signing secret" });
  await expect(secret.getByText(/^whsec_/)).toBeVisible();
  await expectAccessible(page);
  await secret.getByRole("button", { name: "I've stored it" }).click();
  await expect(secret).toBeHidden();

  await expect(page.getByText("http://127.0.0.1:9/hooks/ahanroba")).toBeVisible();
  await expect(page.getByText("Someone moved to another pool stage")).toHaveCount(2);
  await page.getByRole("button", { name: "Send test event" }).click();
  await expect(page.getByText("ahanroba.webhook.test")).toBeVisible();
  await expect(page.getByText(/Queued|Failed/).first()).toBeVisible();
  await expectAccessible(page);

  await page.getByRole("switch", { name: /Send events to/ }).click();
  await expect(page.getByText("Turned off", { exact: false }).first()).toBeVisible();
  await page.reload();
  await expect(page.getByRole("switch", { name: /Send events to/ })).not.toBeChecked();
});
