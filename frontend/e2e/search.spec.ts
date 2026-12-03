import { expect, test } from "@playwright/test";
import { JUP } from "./mints";

test("search by mint navigates to token", async ({ page }) => {
  await page.goto("/");
  const box = page.getByRole("combobox", { name: /search/i });
  await box.fill(JUP);
  await box.press("Enter");
  await expect(page).toHaveURL(new RegExp(`/token/${JUP}$`));
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Jupiter");
});
