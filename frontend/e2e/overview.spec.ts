import { expect, test } from "@playwright/test";

test("overview leads with the headline sentence and a stable page heading", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Solana ecosystem overview");
  const headline = page.getByTestId("headline");
  await expect(headline).toBeVisible();
  await expect(headline).toContainText(/^SOL is (down|up|little changed)/);
  await expect(page.getByRole("heading", { name: "At a glance", level: 2 })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Did tokens just follow SOL today?", level: 2 })).toBeVisible();
  await expect(page.locator("article[data-card]")).toHaveCount(9);
  await expect(page.getByRole("heading", { name: "Which pools are trending?", level: 2 })).toBeVisible();
});

test("stable-value toggle switches the population", async ({ page }) => {
  await page.goto("/");
  const population = page.getByTestId("population");
  await expect(population).toContainText("stable-value tokens excluded");
  const before = await population.textContent();

  const sw = page.getByRole("switch", { name: "Include stable-value tokens" });
  await expect(sw).toHaveAttribute("aria-checked", "false");
  await sw.focus();
  await page.keyboard.press("Enter");

  await expect(page).toHaveURL(/[?&]stablecoins=include/);
  await expect(page.getByRole("switch", { name: "Include stable-value tokens" })).toHaveAttribute("aria-checked", "true");
  await expect(population).not.toHaveText(before ?? "");
  await expect(page.getByTestId("stablecoin-note")).toHaveText("Stable-value tokens included");

  await page.getByRole("switch", { name: "Include stable-value tokens" }).click();
  await expect(page).toHaveURL(/[?&]stablecoins=exclude/);
  await expect(population).toHaveText(before ?? "");
});

test("llms.txt is served as plain text", async ({ request }) => {
  const res = await request.get("/llms.txt");
  expect(res.status()).toBe(200);
  expect(res.headers()["content-type"]).toContain("text/plain");
  expect(await res.text()).toMatch(/^# Solana Intelligence Desk/);
});

test("methodology page explains alerts, co-trading and depth", async ({ page }) => {
  await page.goto("/methodology");
  for (const name of ["Watchlist alerts", "Seen trading alongside (co-trading)", "Exit cost (market depth)"]) {
    await expect(page.getByRole("heading", { level: 2, name })).toBeVisible();
  }
});

test("the header shows the SID mark and the app serves its icons", async ({ page, request }) => {
  await page.goto("/");
  const mark = page.locator("header").getByTestId("sid-mark");
  await expect(mark).toBeVisible();
  await expect.poll(() => mark.evaluate((el: HTMLImageElement) => el.naturalWidth)).toBeGreaterThan(0);
  await expect(page.locator('link[rel="icon"][type="image/svg+xml"]')).toHaveAttribute("href", /\/icon\.svg/);
  const svg = await request.get("/icon.svg");
  expect(svg.status()).toBe(200);
  expect(svg.headers()["content-type"]).toContain("image/svg+xml");
  expect((await request.get("/favicon.ico")).status()).toBe(200);
  expect((await request.get("/apple-icon.png")).status()).toBe(200);
});
