import { ed25519 } from "@noble/curves/ed25519";
import { getAddressDecoder } from "@solana/addresses";
import { createSignInMessageText } from "@solana/wallet-standard-util";
import { expect, test, type Page } from "@playwright/test";
import { JUP } from "./mints";

// A deterministic test keypair (never a real wallet). The page holds only the public key; the
// secret stays in Node and signs through an exposed function.
const SECRET = new Uint8Array(32).fill(42);
const PUBLIC = ed25519.getPublicKey(SECRET);
const ADDRESS = getAddressDecoder().decode(PUBLIC);
const b64 = (b: Uint8Array) => Buffer.from(b).toString("base64");

/** Registers a Wallet Standard wallet (connect + solana:signIn) in every page of this test. */
async function installTestWallet(page: Page) {
  await page.exposeFunction("__e2eSignIn", (input: Record<string, string>) => {
    const message = new TextEncoder().encode(createSignInMessageText({ ...input } as never));
    return { signedMessage: b64(message), signature: b64(ed25519.sign(message, SECRET)) };
  });
  await page.addInitScript(
    ({ address, publicKey }) => {
      const unb64 = (s: string) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
      const account = {
        address,
        publicKey: unb64(publicKey),
        chains: ["solana:mainnet"],
        features: ["solana:signIn"],
      };
      const w = window as unknown as { __e2eSignIn: (i: unknown) => Promise<{ signedMessage: string; signature: string }> };
      const wallet = {
        version: "1.0.0",
        name: "E2E Test Wallet",
        icon: "data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciLz4=",
        chains: ["solana:mainnet"],
        accounts: [],
        features: {
          "standard:connect": { version: "1.0.0", connect: async () => ({ accounts: [account] }) },
          "standard:events": { version: "1.0.0", on: () => () => {} },
          "solana:signIn": {
            version: "1.1.0",
            signIn: async (...inputs: Record<string, string>[]) => {
              const out = await w.__e2eSignIn(inputs[0]);
              return [{ account, signedMessage: unb64(out.signedMessage), signature: unb64(out.signature) }];
            },
          },
        },
      };
      const register = (api: { register: (w: unknown) => void }) => api.register(wallet);
      window.dispatchEvent(new CustomEvent("wallet-standard:register-wallet", { detail: register }));
      window.addEventListener("wallet-standard:app-ready", (e) => register((e as CustomEvent).detail));
    },
    { address: ADDRESS, publicKey: b64(PUBLIC) },
  );
}

test("sign in, star token, see it on /watchlist", async ({ page }) => {
  await installTestWallet(page);

  await page.goto("/watchlist");
  await expect(page.getByRole("heading", { name: "Connect a wallet to see your watchlist" })).toBeVisible();

  await page.getByRole("banner").getByRole("button", { name: "Connect wallet" }).click();
  await expect(page.getByRole("banner").getByRole("button", { name: `Wallet ${ADDRESS}` })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Watched tokens" })).toBeVisible();

  await page.goto(`/token/${JUP}`);
  const star = page.getByRole("button", { name: /(Add to|Remove from) watchlist/ });
  await expect(star).toBeVisible();
  if ((await star.getAttribute("aria-pressed")) === "true") await star.click(); // left over from a prior run
  await expect(page.getByRole("button", { name: "Add to watchlist" })).toHaveAttribute("aria-pressed", "false");
  await page.getByRole("button", { name: "Add to watchlist" }).click();
  await expect(page.getByRole("button", { name: "Remove from watchlist" })).toHaveAttribute("aria-pressed", "true");

  // A report created while signed in is "My research".
  await page.getByRole("button", { name: "Generate report" }).click();
  await page.waitForURL(/\/reports\/[a-z0-9-]+-\d{8}-[a-z0-9]{6}$/, { timeout: 30_000 });
  const slug = page.url().split("/").pop()!;

  await page.goto("/watchlist");
  const tokens = page.getByRole("table", { name: "Watched tokens" });
  await expect(tokens.getByRole("link", { name: /JUP/ })).toBeVisible();
  // CoinGecko attribution sits with the price rows, not only in the global footer.
  await expect(
    page.locator('section[aria-labelledby="wl-tokens"]').getByRole("link", { name: "Data provided by CoinGecko" }),
  ).toBeVisible();
  // "Recent changes" lists the alert seeded by scripts/e2e.sh for JUP.
  const changes = page.locator('section[aria-labelledby="wl-changes"]');
  await expect(changes.getByRole("heading", { name: "Recent changes" })).toBeVisible();
  await expect(changes.getByText(/Trading volume reached 3\.4×/)).toBeVisible();
  await expect(changes.getByRole("link", { name: "JUP" })).toHaveAttribute("href", `/token/${JUP}`);
  await expect(page.getByRole("table", { name: "My research reports, newest first" }).locator(`a[href="/reports/${slug}"]`)).toBeVisible();

  // Sign out: the watchlist is private again.
  await page.getByRole("banner").getByRole("button", { name: `Wallet ${ADDRESS}` }).click();
  await page.getByRole("menuitem", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Connect a wallet to see your watchlist" })).toBeVisible();

  // Leave no watchlist row behind for the next run.
  await page.getByRole("banner").getByRole("button", { name: "Connect wallet" }).click();
  await expect(page.getByRole("heading", { name: "Watched tokens" })).toBeVisible();
  await page.getByRole("button", { name: /Remove JUP from watchlist/ }).click();
  await expect(tokens.getByRole("link", { name: /JUP/ })).toHaveCount(0);
});
