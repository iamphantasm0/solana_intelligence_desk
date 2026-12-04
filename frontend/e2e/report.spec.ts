import { expect, test } from "@playwright/test";
import { JUP } from "./mints";

test("generate a report, open it in a fresh context, list it", async ({ page, browser, baseURL }) => {
  await page.goto(`/token/${JUP}`);
  await page.getByRole("button", { name: "Generate report" }).click();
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

test("a generated report lists its evidence: trades with Solscan links, and a per-statement toggle", async ({ page }) => {
  await page.goto(`/token/${JUP}`);
  await page.getByRole("button", { name: "Generate report" }).click();
  await page.waitForURL(/\/reports\/[a-z0-9-]+-\d{8}-[a-z0-9]{6}$/, { timeout: 30_000 });

  await expect(page.getByTestId("jupiter-label").first()).toHaveText(/Quote by Jupiter/);
  const evidence = page.locator('[data-section="evidence"]');
  await expect(evidence.getByRole("heading", { name: "Evidence", level: 2 })).toBeVisible();
  const trade = evidence.locator('[data-evidence-group="trade"] a').first();
  await expect(trade).toHaveAttribute("href", /^https:\/\/solscan\.io\/tx\/.+/);
  await expect(evidence.locator('[data-evidence-group="source"]')).toBeVisible();

  const toggle = page.locator("details.evidence-toggle summary", { hasText: /^Evidence \(\d+\)$/ }).first();
  await toggle.click();
  await expect(toggle.locator("xpath=..").locator("li").first()).toBeVisible();
});

test("a stored v2 report still opens", async ({ page }) => {
  const res = await page.goto("/reports/legacy-20261201-aaaaab");
  expect(res?.status()).toBe(200);
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Legacy Token");
  await expect(page.getByText("Legacy summary sentence.")).toBeVisible();
  await expect(page.locator('[data-section="evidence"]')).toHaveCount(0);
});

test("a stored report has og/twitter metadata and a PNG share image built from the stored payload", async ({ page, request }) => {
  await page.goto("/reports/legacy-20261201-aaaaab");
  await expect(page.locator('meta[name="twitter:card"]')).toHaveAttribute("content", "summary_large_image");
  const og = await page.locator('meta[property="og:image"]').getAttribute("content");
  expect(og).toBeTruthy();
  const res = await request.get(new URL(og!).pathname);
  expect(res.status()).toBe(200);
  expect(res.headers()["content-type"]).toContain("image/png");
  expect((await res.body()).subarray(1, 4).toString()).toBe("PNG");
});

test("the share image of a missing report is a generic SID image, not an error", async ({ request }) => {
  const res = await request.get("/reports/unknown-20261201-aaaaaa/opengraph-image");
  expect(res.status()).toBe(200);
  expect(res.headers()["content-type"]).toContain("image/png");
});
