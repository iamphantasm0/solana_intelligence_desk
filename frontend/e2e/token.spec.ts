import { expect, test } from "@playwright/test";
import { JUP, WARREN } from "./mints";

test("token page shows price, chart, pools, attribution", async ({ page }) => {
  await page.goto(`/token/${JUP}`);
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Jupiter");
  await expect(page.getByText("Price", { exact: true }).first()).toBeVisible();
  await expect(page.getByText(/\$0\.\d+/).first()).toBeVisible();

  // The read: computed sentences, each marked Fact or Analysis.
  const read = page.getByRole("region", { name: "The read" });
  await expect(read.getByRole("heading", { name: "The read", level: 2 })).toBeVisible();
  await expect(read.locator('[data-kind="fact"]').first()).toContainText("JUP is");
  await expect(read.locator('[data-chip="analysis"]').first()).toBeVisible();

  // Token pages belong to no nav item.
  await expect(page.getByRole("navigation", { name: "Main" }).locator('[aria-current="page"]')).toHaveCount(0);

  const chart = page.getByTestId("price-chart");
  await expect(chart.locator("canvas").first()).toBeVisible();
  await expect(page.getByTestId("chart-source")).toContainText("CoinGecko market chart");

  // Range tabs write ?range= and refetch.
  await page.getByRole("tab", { name: "30D" }).click();
  await expect(page).toHaveURL(/range=30D/);
  await expect(chart.locator("canvas").first()).toBeVisible();

  const pools = page.getByRole("table", { name: "Liquidity pools" });
  await expect(pools).toBeVisible();
  await expect(pools.locator("tbody a").first()).toHaveAttribute("href", /^\/pool\//);
  await expect(page.getByRole("link", { name: "Data provided by CoinGecko" }).first()).toBeVisible();
  await expect(page.getByRole("link", { name: "On-chain data provided by GeckoTerminal" }).first()).toBeVisible();
});

test("onchain-only token renders with notice", async ({ page }) => {
  await page.goto(`/token/${WARREN}`);
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Warren");
  await expect(page.getByTestId("token-notices")).toContainText("Market-cap data not available from CoinGecko");
  await expect(page.getByTestId("chart-source")).toContainText("On-chain: top DEX pool OHLCV");
  await expect(page.getByRole("heading", { name: "Analysis", level: 2 })).toBeVisible();
  await expect(page.getByText("On-chain volume, top DEX pool")).toBeVisible();
  await expect(page.getByText("Not enough history yet (needs 3+ days)")).toBeVisible();
  await expect(page.locator('a[href="/methodology#volume_vs_median"]')).toBeVisible();
});
