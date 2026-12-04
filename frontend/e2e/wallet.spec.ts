import { expect, test } from "@playwright/test";
import { JUP } from "./mints";

test("token page trader links to a wallet profile with tags and trades", async ({ page }) => {
  await page.goto(`/token/${JUP}`);
  const traders = page.getByRole("table", { name: "Top traders of this token, from CoinGecko" });
  await expect(traders).toBeVisible();
  const first = traders.locator("tbody a[href^='/wallet/']").first();
  const href = await first.getAttribute("href");
  await first.click();
  await expect(page).toHaveURL(new RegExp(`${href}$`));

  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByRole("link", { name: "View on Solscan" })).toHaveAttribute("href", /solscan\.io\/account\//);

  // The read: computed sentences marked Fact or Analysis.
  await expect(page.locator('[data-kind="fact"]').first()).toContainText("this wallet made");

  // Tags: the stub's wallet bought one token four times, so the accumulator tag shows, with evidence.
  const tag = page.getByTestId("wallet-tag").first();
  await expect(tag).toHaveText("Accumulator");
  await tag.click();
  await expect(page.locator("a[href^='https://solscan.io/tx/']").first()).toBeVisible();

  await expect(page.getByRole("table", { name: "Tokens this wallet traded in the last 7 days" })).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "Realized PnL (CoinGecko)" })).toBeVisible();
  const trades = page.getByRole("table", { name: "Recent trades by this wallet" });
  await expect(trades.locator("tbody tr").first()).toBeVisible();

  await expect(page.getByTestId("coverage-note")).toContainText("Coverage and limitations");
  await expect(page.getByRole("link", { name: "Data provided by CoinGecko" }).first()).toBeVisible();
});

test("an invalid wallet address shows the not-found page", async ({ page }) => {
  await page.goto("/wallet/not-an-address");
  await expect(page.getByText("Page not found").or(page.getByText("Wallet not found"))).toBeVisible();
});
