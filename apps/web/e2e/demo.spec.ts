import { mkdirSync, readFileSync } from "node:fs";
import path from "node:path";

import { devices, expect, type Page, test } from "@playwright/test";

import { core, signIn } from "./helpers";

type Demo = { email: string; password: string; campaign_id: string };

const demo = JSON.parse(
  readFileSync(process.env.DEMO_FILE ?? path.resolve(process.cwd(), "../../.demo.json"), "utf-8"),
) as Demo;
const media = process.env.MEDIA_DIR ?? path.resolve(process.cwd(), "../../docs/media");
const videos = process.env.VIDEOS_DIR ?? path.resolve(process.cwd(), "test-results/videos");
mkdirSync(media, { recursive: true });
mkdirSync(videos, { recursive: true });

async function login(page: Page): Promise<void> {
  await page.goto(`${core()}/signin`);
  await page.locator('input[name="email"]').fill(demo.email);
  await page.locator('input[name="password"]').fill(demo.password);
  await page.locator('button[type="submit"]').click();
  await page.waitForURL((url) => !url.pathname.startsWith("/signin"));
  await signIn(page);
}

async function settle(page: Page): Promise<void> {
  await page.waitForLoadState("networkidle");
  await page.evaluate(() => document.fonts.ready.then(() => undefined));
}

async function shoot(page: Page, route: string, file: string): Promise<void> {
  await page.goto(route);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await settle(page);
  await page.screenshot({ path: path.join(media, file) });
}

async function hold(page: Page, ms = 1200): Promise<void> {
  await settle(page);
  await page.waitForTimeout(ms);
}

async function keep(page: Page, name: string): Promise<void> {
  await hold(page, 1500);
  const video = page.video();
  await page.close();
  if (video) await video.saveAs(path.join(videos, `${name}.webm`));
}

test("social preview", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 640 });
  await page.goto(`file://${path.resolve(process.cwd(), "../../docs/social/preview.html")}`);
  await settle(page);
  await page.screenshot({ path: path.join(media, "social-preview.png") });
});

test.describe("screenshots", () => {
  test.use({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 2 });

  test("desktop, light and dark", async ({ page }) => {
    await login(page);
    for (const colorScheme of ["light", "dark"] as const) {
      await page.emulateMedia({ colorScheme, reducedMotion: "reduce" });
      await shoot(page, "/", `screenshot-${colorScheme}.png`);
      await shoot(page, "/talent", `screenshot-talent-${colorScheme}.png`);
    }
    await page.emulateMedia({ colorScheme: "light", reducedMotion: "reduce" });
    await shoot(page, "/pools", "screenshot-pools-light.png");
    await shoot(page, "/reports?kind=pools", "screenshot-funnel-light.png");
    await shoot(page, "/reports?kind=freshness", "screenshot-freshness-light.png");
    await page.emulateMedia({ colorScheme: "dark", reducedMotion: "reduce" });
    await shoot(page, `/campaigns/${demo.campaign_id}`, "screenshot-campaign-dark.png");
  });
});

test.describe("mobile", () => {
  const pixel = devices["Pixel 7"];
  test.use({
    viewport: pixel.viewport,
    deviceScaleFactor: pixel.deviceScaleFactor,
    userAgent: pixel.userAgent,
    isMobile: true,
    hasTouch: true,
  });

  test("three key screens on a phone", async ({ page }) => {
    await login(page);
    await page.emulateMedia({ colorScheme: "light", reducedMotion: "reduce" });
    await shoot(page, "/", "mobile-home.png");
    await page.emulateMedia({ colorScheme: "dark", reducedMotion: "reduce" });
    await shoot(page, "/talent", "mobile-talent.png");
    await page.emulateMedia({ colorScheme: "light", reducedMotion: "reduce" });
    await page.getByRole("link", { name: "Maryam Nouri" }).first().click();
    await expect(page.getByRole("heading", { level: 1 })).toContainText("Maryam Nouri");
    await settle(page);
    await page.screenshot({ path: path.join(media, "mobile-profile.png") });
  });
});

test.describe("flows", () => {
  test.use({ viewport: { width: 1280, height: 800 } });

  test("demo-import: a spreadsheet with provenance becomes searchable records", async ({
    page,
  }) => {
    await login(page);
    await page.emulateMedia({ colorScheme: "light" });
    await page.goto("/imports/new");
    await hold(page, 600);
    await page.getByLabel("Batch name").pressSequentially("Autumn careers form", { delay: 50 });
    await page.getByLabel("Source description").fill("The “Work with us” form on the agency site");
    await page.getByRole("checkbox").first().check();
    const run = Date.now().toString(36);
    const csv = [
      "Full name,Email,City,Title,Skills,Gender",
      `Arash Rahimi,arash.${run}@example.test,Tehran,SRE,Kubernetes Prometheus Go,Male`,
      `Mahsa Yazdani,mahsa.${run}@example.test,Karaj,Data analyst,Python SQL Power BI,Female`,
      `Bahar Soltani,bahar.${run}@example.test,Isfahan,UI designer,Figma Design Systems,Female`,
    ].join("\n");
    await page.locator("#imp-files").setInputFiles({
      name: "careers-autumn.csv",
      mimeType: "text/csv",
      buffer: Buffer.from(csv, "utf-8"),
    });
    await hold(page, 800);
    await page.getByRole("button", { name: "Start upload" }).click();
    await page.waitForURL(/\/imports\/imp_/, { timeout: 120_000 });
    await expect(page.getByText("Column mapping").first()).toBeVisible({ timeout: 120_000 });
    await expect(page.getByText("Not imported")).toBeVisible();
    await hold(page, 1800);
    await page.getByRole("button", { name: "Confirm mapping and continue" }).click();
    const finalize = page.getByRole("button", { name: "Commit to the bank" });
    await expect(finalize).toBeVisible({ timeout: 120_000 });
    await hold(page);
    await finalize.click();
    await page.getByRole("dialog").getByRole("button", { name: "Commit to the bank" }).click();
    await expect(page.getByText("Committed").first()).toBeVisible({ timeout: 120_000 });
    await hold(page);
    await page.getByRole("link", { name: "Open talent bank" }).click();
    await expect(page.getByRole("link", { name: "Arash Rahimi" }).first()).toBeVisible();
    await keep(page, "demo-import");
  });

  test("demo-search: a natural-language search fills a pool", async ({ page }) => {
    await login(page);
    await page.emulateMedia({ colorScheme: "light" });
    await page.goto("/search");
    await hold(page, 600);
    await page
      .getByLabel("Natural-language search")
      .pressSequentially("Go developer in Tehran with 5 years of experience", { delay: 45 });
    await page.keyboard.press("Enter");
    const first = page.getByRole("checkbox", { name: /^Select / }).first();
    await expect(first).toBeVisible({ timeout: 60_000 });
    await hold(page, 2000);
    await first.check();
    await page
      .getByRole("checkbox", { name: /^Select / })
      .nth(1)
      .check();
    await hold(page, 600);
    await page.getByRole("button", { name: /Add 2 to a pool/ }).click();
    const dialog = page.getByRole("dialog");
    const pool = `Go engineers ${Date.now().toString(36)}`;
    await dialog.getByLabel(/new pool/i).pressSequentially(pool, { delay: 40 });
    await hold(page, 600);
    await dialog.getByRole("button", { name: "Create and add" }).click();
    await expect(dialog).toBeHidden();
    await page.goto("/pools");
    await expect(page.getByRole("link", { name: new RegExp(pool) })).toBeVisible();
    await keep(page, "demo-search");
  });

  test("demo-campaign: personalised outreach waits for a human approval", async ({ page }) => {
    await login(page);
    await page.emulateMedia({ colorScheme: "light" });
    await page.goto("/campaigns/new");
    await hold(page, 600);
    await page.getByLabel("Campaign name").pressSequentially("Autumn outreach 2026", { delay: 40 });
    await page.getByRole("button", { name: "Next" }).click();
    await page.getByRole("radio").first().click();
    await hold(page, 800);
    await page.getByRole("button", { name: "Next" }).click();
    await hold(page, 800);
    await page.getByRole("button", { name: "Create draft" }).click();
    await page.waitForURL(/\/campaigns\/cmp_/);
    await hold(page, 1500);
    await page.getByRole("tab", { name: "Audience & preview" }).click();
    await expect(page.getByText("Message check passed")).toBeVisible({ timeout: 120_000 });
    await hold(page, 1500);
    await page.mouse.wheel(0, 700);
    await hold(page, 1500);
    await page.getByRole("button", { name: "Send for approval" }).first().click();
    await page
      .getByLabel("Note for the approver")
      .pressSequentially("Checked the samples; ready to send", { delay: 30 });
    await page.getByRole("dialog").getByRole("button", { name: "Send for approval" }).click();
    await expect(page.getByRole("link", { name: "Awaiting approval" })).toBeVisible();
    await page.goto("/approvals");
    await expect(page.getByText("“Checked the samples; ready to send”").first()).toBeVisible();
    await keep(page, "demo-campaign");
  });
});
