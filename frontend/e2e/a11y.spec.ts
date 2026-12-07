import { expect, test, type Locator, type Page } from "@playwright/test";
import { JUP } from "./mints";

/** Press Tab until `target` has focus (or give up), so the spine is proven reachable by keyboard alone. */
async function tabTo(page: Page, target: Locator, max = 400) {
  await page.locator("body").click({ position: { x: 1, y: 1 } });
  for (let i = 0; i < max; i++) {
    await page.keyboard.press("Tab");
    if (await target.evaluate((el) => el === document.activeElement).catch(() => false)) return;
  }
  throw new Error("target never received keyboard focus");
}

test("sortable table headers carry aria-sort, exactly one is active", async ({ page }) => {
  await page.goto("/discover");
  const sortable = page.locator("th[aria-sort]");
  expect(await sortable.count()).toBeGreaterThanOrEqual(4);
  await expect(page.locator('th[aria-sort="ascending"], th[aria-sort="descending"]')).toHaveCount(1);
});

test("the demo spine is reachable by keyboard, with a visible focus ring", async ({ page }) => {
  await page.goto(`/token/${JUP}`);

  // token page -> wallets section -> wallet profile
  const traders = page.getByRole("table", { name: "Top traders of this token, from CoinGecko" });
  const walletLink = traders.locator("tbody a[href^='/wallet/']").first();
  await tabTo(page, walletLink);
  const outline = await walletLink.evaluate((el) => getComputedStyle(el).outlineStyle);
  expect(outline).not.toBe("none");
  const href = await walletLink.getAttribute("href");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(new RegExp(`${href}$`));

  // back to the token, depth control, generate report, report page, then the watchlist link
  await page.goto(`/token/${JUP}`);
  const depthInput = page.getByRole("region", { name: "What would selling it return?" }).getByLabel(/Add a size to compare/);
  await tabTo(page, depthInput);

  const generate = page.getByRole("button", { name: "Generate report" });
  await tabTo(page, generate);
  await page.keyboard.press("Enter");
  await page.waitForURL(/\/reports\/[a-z0-9-]+-\d{8}-[a-z0-9]{6}$/, { timeout: 30_000 });

  await tabTo(page, page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Watchlist" }));
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/watchlist$/);
});

test("the report page has a single CoinGecko attribution link per block", async ({ page }) => {
  await page.goto("/reports/legacy-20261201-aaaaab");
  const blocks = page.locator("p[data-variant]");
  const n = await blocks.count();
  for (let i = 0; i < n; i++) {
    await expect(blocks.nth(i).locator('a[href="https://www.coingecko.com"]')).toHaveCount(1);
  }
});
