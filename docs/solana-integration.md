# Solana integration

SID is read-only on Solana. It reads on-chain market data through CoinGecko, signs users in with
their wallet, links evidence to Solscan and asks Jupiter for price quotes. It never sends, builds or
signs a transaction.

## On-chain data and mint identity

- A token is identified by its Solana **mint address** (base58). The mint is the key in the database,
  in URLs (`/token/{mint}`) and in API paths. Addresses are validated as Solana addresses before any
  work is done.
- CoinGecko's on-chain endpoints (network `solana`) supply pools, trades, top traders, top holders and
  wallet history. The endpoint list is in [coingecko-integration.md](coingecko-integration.md).
- A registry job maps mints to CoinGecko coin ids from `/coins/list?include_platform=true`. Native SOL
  has no mint and wrapped SOL maps to `wrapped-solana`, so SOL is handled as a base asset
  (see the SOL base asset section of [methodology.md](methodology.md)).
- A token with no CoinGecko id is "unlisted". Its volume comparisons use on-chain pool data only, and
  the source is shown with the number. Sources are never mixed in one ratio.

## Sign In With Solana (SIWS)

Wallet sign-in proves ownership of an address. It sends no transaction and costs no fee. Code is in
`backend/app/auth/` and `backend/app/api/v1/auth.py`.

**Flow.**

1. `POST /api/v1/auth/nonce` with the wallet address. The server returns the exact
   `SolanaSignInInput` to sign: domain, address, a fixed statement, URI, version `1`, chain id, a
   16-character alphanumeric nonce, `issuedAt` and `expirationTime` (5 minutes). The input is stored in
   Redis at `siws:nonce:<nonce>` with a 300 s lifetime.
2. The browser asks the wallet to sign it, with the Wallet Standard `solana:signIn` feature, or with
   `solana:signMessage` over the canonical SIWS text when the wallet has no `signIn`.
3. `POST /api/v1/auth/verify` sends the nonce and the wallet's output. The server verifies the
   signature and the policy, consumes the nonce, upserts the user and wallet, and starts a session.

**Verification design.** `siws.py` is a Python port of `verifySignIn` from
`@solana/wallet-standard-util` 1.2.0 (`signIn.ts`, `signMessage.ts`, `util.ts`):

- the 32-byte public key must base58-encode to the claimed address;
- the signed message is parsed with the reference grammar (anchored, strict UTF-8);
- every field of the server-issued input must equal the parsed field, with absent matching absent;
- the canonical text rebuilt from the parsed fields must be byte-equal to the signed bytes;
- the ed25519 signature is checked with PyNaCl (libsodium), which uses strict RFC 8032 rules, like the
  reference's `ed25519.verify(..., { zip215: false })`.

**Reference vectors.** `frontend/scripts/gen-siws-vectors.ts` (`npm run siws:vectors`) runs the reference
TypeScript implementation on test keypairs and writes `backend/tests/fixtures/siws_vectors.json`
(19 vectors: valid minimal and full messages, and tampered, reordered, mismatched and off-chain cases).
The Python tests assert that `verify_sign_in` agrees with the reference on every vector, and
`scripts/check.sh` fails if regenerating the vectors changes the committed file.

**Server policy** (`policy.py`) covers what the reference leaves to the application. The domain must
equal `PUBLIC_DOMAIN`, the URI `PUBLIC_BASE_URL`, the chain id `SIWS_CHAIN_ID` and the version `1`. The
nonce must match. `issuedAt` must match the stored value and not be more than 30 s in the future, and
the message must not be expired. `notBefore`, `requestId` and `resources` are refused unless the server
issued them.

**Single-use nonce.** The stored nonce is read first and consumed with an atomic `GETDEL` only after the
signature and policy pass. If `GETDEL` returns nothing, another request used it and the call is
refused with `nonce_used`. A failed attempt does not consume the nonce; failed attempts are bounded by
the `AUTH` rate limit (10 a minute per IP) and the 300 s lifetime.

**Session cookie.** On success the server creates a random opaque session id and sets it in the `sid`
cookie: `HttpOnly`, `Secure`, `SameSite=Lax`, path `/`, lifetime `SESSION_TTL_SECONDS` (7 days by
default). Redis holds the session under the SHA-256 of the id, so a Redis dump has no usable cookie
values. Any session sent with the request is revoked first, so a session id cannot be fixed in advance.
Logout deletes the session server-side. Sign-in, nonce and logout routes also require a same-origin
request.

**Accepted message formats.** Only plain SIWS UTF-8 text, as produced by `createSignInMessageText`.
This works with Wallet Standard `solana:signIn` 1.0.0 and 1.1.0 (the client never sets
`useOffchainMessage`) and with the `signMessage` fallback. These are refused with
`unsupported_message_format`:

- an output whose `signedMessageFormat.kind` is `offchainMessage`;
- a signed message that starts with the off-chain signing-domain prefix `\xffsolana offchain`;
- a signed message that does not parse as SIWS text, or is longer than 2,048 bytes.

If a wallet answers `signIn` with an off-chain envelope, the client retries once with plain
`signMessage`. Off-chain message support is not implemented.

**chainId decision.** `SIWS_CHAIN_ID` must be one of the values the SIWS grammar allows: `mainnet`,
`testnet`, `devnet`, `localnet`, `solana:mainnet`, `solana:testnet`, `solana:devnet`. The TypeScript type
is a plain string, so the grammar is the authority, and the settings validator refuses anything else.
The default is `mainnet`. The plan was to confirm in Phantom, Solflare and Backpack that they accept
it, and to switch to `solana:mainnet` and record the result here if any wallet refused. No such result
has been recorded, so this is unconfirmed: if a wallet refuses `mainnet`, set
`SIWS_CHAIN_ID=solana:mainnet` and restart the api.

What a session is used for: the watchlist and its "Recent changes" alerts, and listing the user's own
reports. Reading the site needs no sign-in.

## Solscan evidence links

Every claim that rests on a transaction or a wallet links to Solscan so a reader can check it:

- transactions: `https://solscan.io/tx/<hash>` (wallet activity, behaviour-tag evidence, report evidence);
- wallets: `https://solscan.io/account/<address>`;
- tokens: `https://solscan.io/token/<mint>` (token page external links).

The links are built from addresses and hashes that CoinGecko returned. Evidence lists are capped
(a tag lists at most 10 transactions, most recent first, plus the count of supporting trades).

## Jupiter: quote-only market depth

The "What would selling it return?" panel (exit cost) shows what selling $100, $1,000, $10,000 and $50,000 (or a custom
size from $10 to $1,000,000) would cost, in two ways: a constant-product pool model from CoinGecko
reserves, and a Jupiter quote against USDC.

- The only Jupiter request is `GET /swap/v2/order` **without a `taker`**. Jupiter then returns a quote
  and `transaction: null`. SID never builds a transaction, never signs, and has no swap, trade or
  connect-to-trade control anywhere. The depth code has no wallet input.
- The API key (`JUPITER_API_KEY`, optional) is sent only in the `x-api-key` header and is never logged.
  Without a key the panel marks the Jupiter route unavailable and still shows the pool model.
- A Redis pacer spaces live calls at `JUPITER_RATE_LIMIT_PER_SEC` (default 1, the free key's limit).
  Quotes are cached for 60 s (10 min max stale) and rounded to three significant digits so nearby
  prices share a quote. Jupiter calls spend none of the CoinGecko budget.
- Each part fails alone: a Jupiter failure leaves the pool model and the other sizes in place. The
  page reports a cost as a number with no verdict. See "Exit cost (market depth)" in [methodology.md](methodology.md).
