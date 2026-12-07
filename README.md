<img src="frontend/public/brand/sid/sid-mark.svg#gh-dark-mode-only" alt="SID logo" width="64" height="64"><img src="frontend/public/brand/sid/sid-mark-light.svg#gh-light-mode-only" alt="SID logo" width="64" height="64">

# Solana Intelligence Desk (SID)

**Live site: https://sid.iamphantasm0.xyz**

For LLMs and agents: [llms.txt](https://sid.iamphantasm0.xyz/llms.txt) lists the pages, API and docs.

**What do a Solana token's numbers actually mean?**

SID is a research desk for long-tail Solana tokens. It turns CoinGecko market and on-chain data into
plain sentences, and shows the evidence behind each one.

Built for the CoinGecko Long Tail hackathon (Superteam Earn, Analytics track, 1 to 15 Dec 2026).

## Why it exists

Long-tail Solana tokens are hard to read. A price chart does not say whether a 24h volume of $2M is
normal for that token, how much of its liquidity sits in one pool, who is trading it, or what it
would cost to sell a given amount. The numbers are there, but they are scattered across endpoints
and easy to misread.

SID answers four questions for each token, and says what its numbers mean:

- **What do the numbers mean?** Volume against the token's own recent median, liquidity, pool share
  and buy/sell balance, each in a plain sentence.
- **Who is trading it?** Top traders and holders, with behaviour tags such as `accumulator` or
  `large_trader`. Every tag lists the transactions it rests on.
- **What would selling it return?** What a sale of $100 to $50,000 returns now, and its exit cost (the all-in cost), from a pool model and a
  Jupiter quote. This is market-depth research. SID has no swap, no signing and no trade button.
- **What is the evidence?** Every sentence is either a fact (numbers only) or an analysis that points
  at a fact. Wallets and transactions link to Solscan.

SID gives analysis, not investment advice. It does not say what to buy or sell, and it does not rate
tokens or wallets as safe or unsafe.

## What you can do on the site

- **Overview.** An insight-first reading of the tracked Solana tokens: a headline, key tiles, and
  cards on what stands out today. No sign-in needed.
- **Discover and search.** Browse the tracked set, sort it, or search by name, symbol or mint.
- **Token pages.** The read (plain-language summary), price chart, pools, indicators with their
  methodology, "What would selling it return?" (exit cost), and "Who is trading this?".
- **Wallet profiles.** A wallet's recent activity, behaviour tags with their evidence transactions,
  and "Seen trading alongside" (other wallets that traded the same tokens at nearly the same time).
- **Research reports.** Generate an evidence-backed report for a token. Reports are stored
  unchanged, have a share link, and show a link preview (og:image) when posted.
- **Sign in with a Solana wallet.** Sign-In With Solana (SIWS): one signature, no transaction, no
  fee. Signed-in users get a watchlist and a "Recent changes" feed of alerts (volume at 2× the usual
  day, liquidity down 20% or more against about 24 hours ago). Alerts cover tokens SID refreshes on a
  schedule (the tracked set and the 10 most-starred others); a newly added token needs a few days of
  volume history and about a day of liquidity history.
- **Methodology.** `/methodology` explains each indicator, tag and alert rule.

## Screenshots

<!-- screenshots: captured from https://sid.iamphantasm0.xyz on 5 Dec 2026 -->

![Overview](docs/screenshots/overview.png)
*Overview: the day's reading of the tracked Solana tokens.*

![Token page](docs/screenshots/token.png)
*Token page (WIF): how deep the market is, model against a Jupiter quote, and who is trading.*

![Wallet profile](docs/screenshots/wallet.png)
*Wallet profile: behaviour tags with the transactions behind them.*

![Research report](docs/screenshots/report.png)
*Research report (YZY): facts and analysis, each with its evidence.*

## How CoinGecko API is used

SID is built on the CoinGecko Pro API (Analyst plan). All calls are server-side: the key never reaches
the browser. Every call goes through one cache layer (`cached_fetch`) and a budget guard
(`BudgetGuard`). The API serves normalised views only, with no raw pass-through.

| Endpoint | Used for |
| --- | --- |
| `/coins/list?include_platform=true` | Registry: maps Solana mints to CoinGecko ids |
| `/coins/markets` (by category, by ids) | Core and watch-set market rows; stablecoin category membership |
| `/coins/{id}` | Coin detail on token pages |
| `/coins/{id}/market_chart` | Price charts and the 7-day volume baseline |
| `/onchain/networks/solana/tokens/multi/{addresses}` | On-chain liquidity and top pools, 50 mints per call |
| `/onchain/networks/solana/tokens/{mint}`, `/info`, `/pools` | On-chain token data, metadata and pools |
| `/onchain/networks/solana/pools/{address}` (also with `include_composition`) | Pool detail and reserve composition for the depth model |
| `/onchain/networks/solana/pools/{address}/ohlcv/{hour,day}` | Pool charts and the unlisted-token baseline |
| `/onchain/networks/solana/trending_pools` | Trending pools on the overview |
| `/onchain/networks/solana/tokens/{mint}/trades` | Recent token trades |
| `/onchain/networks/solana/tokens/{mint}/top_traders` | "Who is trading this?": top traders |
| `/onchain/networks/solana/tokens/{mint}/top_holders` | "Who is trading this?": top holders |
| `/onchain/networks/solana/wallets/{address}/trades` | Wallet profile activity, tags and co-trading |
| `/onchain/wallets/{address}/pnl?networks=solana` | Wallet profile PnL figures (not used for tags) |
| `/search`, `/onchain/search/pools` | Search |
| `/ping` | Health probe |

Each endpoint has its own fresh time and maximum stale age. When CoinGecko or a quota refuses, SID
serves the last value marked `stale` instead of failing. Scheduled background refreshes and
interactive page loads have separate monthly budgets, so page traffic cannot starve the refreshes.
Details: [docs/coingecko-integration.md](docs/coingecko-integration.md) (endpoint map, cache
policies, budget classes) and [docs/capability-matrix.md](docs/capability-matrix.md) (measured
limits and the budget table).

## How Solana is used

- **On-chain data.** Tokens are identified by their Solana mint address. Pools, trades, top traders,
  holders and wallet history come from CoinGecko's on-chain endpoints for the `solana` network.
- **Sign In With Solana (SIWS).** Wallet sign-in uses the Wallet Standard `solana:signIn` feature,
  with a `signMessage` fallback. The server verifies the ed25519 signature with PyNaCl, in a port of
  the reference `verifySignIn` from `@solana/wallet-standard-util`. Each nonce works once. Sign-in
  sends no transaction and costs no fee.
- **Solscan evidence links.** Wallets and transaction hashes shown as evidence link to Solscan, so a
  reader can check each claim on chain.
- **Jupiter depth quotes.** The depth panel asks Jupiter's Swap API for a quote only, with no
  `taker`, so Jupiter returns no transaction. SID never builds, signs or sends a swap.

Details: [docs/solana-integration.md](docs/solana-integration.md).

## Built during the hackathon

Built during the hackathon: first commit 2 Dec 2026. The history runs from `c2e160c` (2 Dec 2026)
to `8453f99` (4 Dec 2026): 125 commits, `c2e160c` to `8453f99` inclusive. Check it with
`git log --reverse --format='%h %ad' --date=short`.

## Run it yourself

Needs Python 3.12 with [uv](https://docs.astral.sh/uv/), Node and npm, and a CoinGecko Pro API key.
Postgres and Redis are needed for the full app; the Docker dev stack provides both.

```bash
cp .env.example backend/.env   # then set COINGECKO_API_KEY (JUPITER_API_KEY is optional)
docker compose -f infra/docker-compose.yml -f infra/docker-compose.dev.yml up --build -d
docker compose -f infra/docker-compose.yml -f infra/docker-compose.dev.yml run --rm migrate
# open http://localhost:8080
```

The tests need no API key: they use recorded CoinGecko fixtures and a stub server. Run
`scripts/check.sh` for the quality gates.

Full guide, with every environment variable and the production deploy: [docs/deploy.md](docs/deploy.md).

## Documentation

- [docs/methodology.md](docs/methodology.md): how every indicator, tag, alert and depth figure is computed
- [docs/capability-matrix.md](docs/capability-matrix.md): what the CoinGecko endpoints give, measured limits, budget table
- [docs/architecture.md](docs/architecture.md): services and data flow
- [docs/coingecko-integration.md](docs/coingecko-integration.md): endpoint map, cache policy, budget classes
- [docs/solana-integration.md](docs/solana-integration.md): on-chain data, SIWS, Solscan, Jupiter
- [docs/deploy.md](docs/deploy.md): setup, environment variables, deploy
- [docs/runbook.md](docs/runbook.md): VPS operations

## Attribution

![CoinGecko](frontend/public/brand/coingecko-logo.svg#gh-dark-mode-only)

Data provided by [CoinGecko](https://www.coingecko.com). The site shows the official CoinGecko
logo next to CoinGecko data. On-chain pool data comes from
[GeckoTerminal](https://www.geckoterminal.com), part of the CoinGecko API.
