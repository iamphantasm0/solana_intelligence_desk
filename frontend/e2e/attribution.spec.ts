import { expect, test, type Page } from "@playwright/test";
import { JUP } from "./mints";

async function expectCoinGeckoAttribution(page: Page) {
  const logo = page.getByRole("img", { name: "CoinGecko", exact: true }).first();
  await expect(logo).toBeVisible();
  await expect(page.locator('a[href="https://www.coingecko.com"]').first()).toBeVisible();
  await expect(page.locator('a[href="https://www.coingecko.com"]:has(img[alt="CoinGecko"])').first()).toBeVisible();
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
