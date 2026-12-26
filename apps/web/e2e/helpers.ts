import AxeBuilder from "@axe-core/playwright";
import { expect, type Page } from "@playwright/test";

export const core = (): string => {
  const value = process.env.OIDC_ISSUER;
  if (!value) throw new Error("Missing required environment variable OIDC_ISSUER");
  return value;
};

export function unique(prefix: string): string {
  return `${prefix}.${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
}

export async function signUp(
  page: Page,
  { name, org }: { name: string; org: string },
): Promise<string> {
  const email = `${unique("pw")}@e2e.test`;
  await page.goto(`${core()}/signup`);
  await page.locator('input[name="kind"][value="hiring"]').check();
  await page.locator('input[name="name"]').fill(name);
  await page.locator('input[name="email"]').fill(email);
  await page.locator('input[name="password"]').fill("Ahanroba-e2e-pass-1404");
  await page.locator('input[name="org_name"]').fill(org);
  await page.locator('input[name="terms"]').check();
  await page.locator('button[type="submit"]').click();
  await page.waitForURL(
    (url) => url.pathname.startsWith("/account") || url.pathname.startsWith("/verify"),
  );
  return email;
}

export async function signIn(page: Page, path = "/login"): Promise<void> {
  await page.goto(path);
  await page.getByRole("link", { name: /Sign in with Resana|ورود با رسانا/ }).click();
  await page.waitForURL(
    (url) => !url.pathname.includes("/login") && !url.pathname.startsWith("/bff"),
  );
}

export async function expectAccessible(page: Page): Promise<void> {
  await page.waitForLoadState("networkidle");
  await page.evaluate(() =>
    Promise.all(
      document
        .getAnimations()
        .filter((animation) => animation.effect?.getTiming().iterations !== Infinity)
        .map((animation) => animation.finished.catch(() => undefined)),
    ),
  );
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  const serious = results.violations.filter(
    (v) => v.impact === "serious" || v.impact === "critical",
  );
  expect(
    serious,
    serious.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`).join("\n"),
  ).toEqual([]);
}
