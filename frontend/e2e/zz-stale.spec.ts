import { execFileSync } from "node:child_process";
import path from "node:path";
import { expect, test } from "@playwright/test";

// Makes the cached tracked rows look 20 minutes old (stale but still servable: the market
// policy allows 30 min) while the stub CoinGecko fails every request, then checks the overview
// degrades to "Stale" badges / "temporarily unavailable" panels instead of an error page.
const INFRA = path.resolve(__dirname, "../../infra");
const COMPOSE = [
  "compose",
  "-p",
  "sid-e2e",
  "-f",
  path.join(INFRA, "docker-compose.yml"),
  "-f",
  path.join(INFRA, "docker-compose.dev.yml"),
  "-f",
  path.join(INFRA, "docker-compose.e2e.yml"),
];

function redis(...args: string[]): string {
  return execFileSync("docker", [...COMPOSE, "exec", "-T", "redis", "redis-cli", ...args], {
    encoding: "utf8",
  }).trim();
}

function setStub(mode: "ok" | "fail") {
  // The stub is not published; reach it from inside the api container.
  const py = `import urllib.request as u; u.urlopen(u.Request('http://stub:9010/__control/mode', data=b'{"mode": "${mode}"}', method='POST'))`;
  execFileSync("docker", [...COMPOSE, "exec", "-T", "api", "python", "-c", py], { encoding: "utf8" });
}

test.afterAll(() => {
  setStub("ok");
});

test("stale upstream shows as-of badge", async ({ page }) => {
  test.setTimeout(120_000);
  for (const part of ["market", "onchain"]) {
    const key = `tracked:core:${part}`;
    const obj = JSON.parse(redis("get", key));
    obj.built_at = new Date(Date.now() - 20 * 60_000).toISOString();
    redis("set", key, JSON.stringify(obj), "keepttl");
  }
  setStub("fail");

  // The web tier caches the overview for up to 30s, so poll until the new state shows.
  await expect
    .poll(
      async () => {
        const res = await page.goto("/");
        expect(res?.status()).toBeLessThan(500);
        return await page.locator('[data-stale="true"]').count();
      },
      { timeout: 60_000, intervals: [2_000] },
    )
    .toBeGreaterThan(0);

  await expect(page.getByText("Stale").first()).toBeVisible();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Solana ecosystem overview");
});
