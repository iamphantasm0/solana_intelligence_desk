import { expect, test } from "@playwright/test";
import { POOL } from "./mints";

test("pool page renders", async ({ page }) => {
  await page.goto(`/pool/${POOL}`);
  await expect(page.getByRole("heading", { level: 1 })).toContainText("MONERO / SOL");
  await expect(page.getByText("Base / quote")).toBeVisible();
  await expect(page.getByRole("img", { name: /buys and .* sells/ })).toBeVisible();
  await expect(page.getByTestId("price-chart").locator("canvas").first()).toBeVisible();
  await expect(page.getByTestId("chart-source")).toContainText("On-chain");
  await expect(page.getByRole("link", { name: "On-chain data provided by GeckoTerminal" }).first()).toBeVisible();
});
