import { expect, test } from "@playwright/test";
import { JUP } from "./mints";

test("generate a report, open it in a fresh context, list it", async ({ page, browser, baseURL }) => {
  await page.goto(`/token/${JUP}`);
  await page.getByRole("button", { name: "Generate research report" }).click();
  await page.waitForURL(/\/reports\/[a-z0-9-]+-\d{8}-[a-z0-9]{6}$/, { timeout: 30_000 });
  const url = page.url();
  const slug = url.split("/").pop()!;

  const ctx = await browser.newContext({ baseURL: baseURL ?? undefined });
  try {
    const fresh = await ctx.newPage();
    await fresh.goto(url);
    const title = await fresh.getByRole("heading", { level: 1 }).textContent();
    expect(title).toContain("Jupiter");
    await expect(fresh.locator('[data-kind="fact"]').first()).toBeVisible();
    await expect(fresh.locator('[data-kind="analysis"]').first()).toBeVisible();
    await expect(fresh.getByText("Analysis", { exact: true }).first()).toBeVisible();
    await expect(fresh.getByText(/Data as of/).first()).toBeVisible();
    await expect(fresh.getByRole("link", { name: "Data provided by CoinGecko" }).first()).toBeVisible();
    await expect(fresh.getByRole("link", { name: /Methodology v/ })).toHaveAttribute("href", "/methodology");
    await expect(fresh.getByRole("button", { name: "Copy link" })).toBeVisible();
  } finally {
    await ctx.close();
  }

  await page.goto("/reports");
  await expect(page.locator(`a[href="/reports/${slug}"]`).first()).toBeVisible();
});

test("unknown report slug is a 404 page", async ({ page }) => {
  const res = await page.goto("/reports/unknown-20261201-aaaaaa");
  expect(res?.status()).toBe(404);
});
