import { expect, test, type Page } from "@playwright/test";
import { JUP } from "./mints";

async function expectCoinGeckoAttribution(page: Page) {
  const logo = page.locator('a[href="https://www.coingecko.com"] img[src*="coingecko-logo"]').first();
  await expect(logo).toBeVisible();
  await expect(page.locator('a[href="https://www.coingecko.com"]').first()).toBeVisible();
  // One link per attribution block: the logo is decorative inside it.
  await expect(page.locator('a[href="https://www.coingecko.com"]:has(img[src*="coingecko-logo"])').first()).toBeVisible();
  await expect(page.locator('p[data-variant] a[href="https://www.coingecko.com"]').first()).toHaveAccessibleName("Data provided by CoinGecko");
}

test("overview carries the CoinGecko logo and link", async ({ page }) => {
  await page.goto("/");
  await expectCoinGeckoAttribution(page);
});

test("token page carries the CoinGecko logo and link", async ({ page }) => {
  await page.goto(`/token/${JUP}`);
  await expectCoinGeckoAttribution(page);
});

test("report page carries the CoinGecko logo and link", async ({ page }) => {
  await page.goto(`/token/${JUP}`);
  await page.getByRole("button", { name: "Generate report" }).click();
  await page.waitForURL(/\/reports\/[a-z0-9-]+-\d{8}-[a-z0-9]{6}$/, { timeout: 30_000 });
  await expectCoinGeckoAttribution(page);
});

test("pages send a Report-Only CSP with a per-request nonce and nothing enforcing", async ({ request }) => {
  const a = await request.get("/");
  const b = await request.get("/");
  const ra = a.headers()["content-security-policy-report-only"];
  const rb = b.headers()["content-security-policy-report-only"];
  expect(ra).toContain("frame-ancestors 'none'");
  expect(ra).toMatch(/script-src 'self' 'nonce-[A-Za-z0-9+/=]+'/);
  expect(ra).not.toEqual(rb);
  expect(a.headers()["content-security-policy"]).toBeUndefined();
});
