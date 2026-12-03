# Build Thesis: Solana Intelligence Desk

**Hackathon:** Long Tail: Analytics, Data & Media with CoinGecko Data  
**Hackathon period:** 1–15 December 2026  
**Product category:** Analytics, Data & Media  
**Working product name:** Solana Intelligence Desk  
**Deployment:** VPS, with Cloudflare Pages as an optional frontend hosting layer

---

## 1. What It Is

Solana Intelligence Desk is an ecosystem research and market intelligence platform designed to make the Solana ecosystem easier to understand, investigate and monitor.

It brings together market data, on-chain token and liquidity information, market activity and wallet context into one interface.

Rather than presenting users with disconnected token prices, charts and blockchain statistics, the platform aims to help them understand what is happening in the ecosystem, identify meaningful changes and investigate the data behind those changes.

The product is inspired by the broader ecosystem intelligence approach of [hl.eco](https://hl.eco/), particularly its combination of ecosystem discovery, analytics and research.

However, this is not intended to be a Hyperliquid Explorer clone. It will be built specifically around Solana, using CoinGecko's market data and on-chain data infrastructure.

### The core idea

A user should be able to:

1. Understand the current state of the Solana ecosystem.
2. Discover tokens and sectors attracting market activity.
3. Investigate individual tokens and their liquidity conditions.
4. Examine the pools and markets where those tokens trade.
5. Connect a Solana wallet and maintain a personalised research/watchlist context.
6. Turn the information into understandable, shareable research.

The central product principle is:

**Move from seeing market activity to understanding what is happening and why.**

The platform is an analytics and research tool, not a trading terminal or investment advisory service.

---

## 2. The Problem

Solana's ecosystem contains a large number of tokens, projects, DEX pools and markets.

The information required to understand these markets is fragmented across different interfaces and data sources.

A user investigating a token may need to visit several platforms to understand:

- Its current market price and market capitalisation.
- Its trading volume and historical performance.
- Its liquidity and available trading pools.
- Where its liquidity is concentrated.
- Whether trading activity is increasing or declining.
- How the token compares with other assets in its category.
- Whether the observed activity represents sustained interest or a short-lived spike.

Most interfaces focus on displaying individual metrics. The user is left to interpret the information and connect the dots.

Solana Intelligence Desk aims to provide that missing research layer.

---

## 3. Product Features

The product will be organised around five primary areas.

### 3.1 Ecosystem Overview

A central dashboard providing a high-level view of Solana market activity.

**Features:**

- SOL price and market performance.
- Selected Solana ecosystem token performance.
- Market capitalisation and trading volume.
- Top gainers and losers.
- Trending tokens.
- Market activity over selected time periods.
- Category and sector performance.
- Notable changes in trading volume and liquidity.

**Purpose:** Give users a starting point for understanding the current state of the ecosystem.

### 3.2 Market Discovery

A research interface for discovering tokens and identifying changes in market activity.

**Features:**

- Search tokens by name, symbol or contract address.
- Browse selected Solana tokens.
- Rank tokens by market capitalisation, volume and price performance.
- Identify tokens experiencing unusual volume changes.
- Compare selected tokens.
- Explore token categories and market narratives.
- View historical performance.

**Purpose:** Help users identify what is attracting attention in the market and investigate it further.

### 3.3 Token Intelligence

An individual research page for every supported token.

**Features:**

- Token overview and metadata.
- Price and market capitalisation.
- Historical price charts.
- Trading volume history.
- Liquidity overview.
- Available DEX pools.
- Pool-level liquidity and trading activity.
- Recent trades where supported.
- Price and liquidity changes over time.
- Links to relevant external resources.

**Purpose:** Provide enough context to investigate a token without jumping between multiple platforms.

### 3.4 Wallet Context

A Solana wallet connection and personal research feature.

**Features:**

- Connect a Solana wallet.
- Verify wallet ownership through a signed message.
- Associate a wallet with a user's research profile.
- Maintain a personal token watchlist.
- Save selected tokens and research pages.
- View relevant market information for saved assets.

The initial implementation will focus on wallet connection and personalised research rather than attempting to build a comprehensive wallet performance analytics engine.

Wallet balances, transaction history and advanced PnL analytics are potential extensions, subject to data-source and endpoint validation.

**Purpose:** Make the platform more useful to individual Solana participants rather than limiting it to anonymous market browsing.

### 3.5 Research and Market Reports

A reporting layer that converts market data into understandable summaries.

**Features:**

- Token research summaries.
- Ecosystem activity summaries.
- Daily or periodic market reports.
- Selected market movers and notable changes.
- Historical comparisons.
- Shareable token research pages.
- Shareable market reports.

Reports must be grounded in retrieved data. Any generated interpretation should distinguish measured facts from analysis.

**Purpose:** Make the platform useful for research, content creation and market monitoring, not just dashboard browsing.

---

## 4. What We Will Actually Build

The hackathon build must be achievable within the 1–15 December period.

The objective is not to deliver every feature listed above. It is to build a working, coherent product that demonstrates the central idea and makes meaningful use of CoinGecko data.

### MVP scope

| Area | What will be implemented |
|---|---|
| Ecosystem overview | SOL and selected Solana market indicators, market activity and token rankings |
| Market discovery | Token search, discovery and sorting |
| Token intelligence | Token details, price charts, volume, liquidity and pool information |
| On-chain data | Solana token and DEX pool data through CoinGecko |
| Wallet integration | Solana wallet connection, signed ownership verification and watchlists |
| Research | Data-backed token summaries and a shareable market report |
| Attribution | CoinGecko attribution wherever its data is displayed |

### Priority 1: Essential

These features must work before submission:

1. A functional ecosystem overview.
2. Searchable Solana token discovery.
3. Individual token research pages.
4. Historical price and market data visualisation.
5. Solana DEX pool and liquidity information.
6. A meaningful Solana wallet integration.
7. CoinGecko attribution.
8. A publicly accessible deployment.

### Priority 2: Important improvements

Build these after the essential workflow is stable:

- Token comparison.
- Volume and liquidity change indicators.
- Trending market categories.
- Research summaries.
- Shareable reports.
- Personalised watchlists.

### Priority 3: If time permits

- More sophisticated market-quality metrics.
- Automated daily reports.
- Additional wallet analytics.
- More advanced ecosystem activity visualisations.

---

## 5. What We Will Not Build

The following features are deliberately excluded from the initial hackathon scope.

This is to prevent the project from becoming too broad and to prioritise a complete, working product.

| Excluded feature | Reason |
|---|---|
| Trading terminal | Trading execution introduces additional complexity and is not the product's primary purpose |
| Swap functionality | Requires transaction execution, routing and additional integrations |
| Automated trading bots | Outside the analytics and research focus |
| Comprehensive wallet PnL engine | Requires deeper historical wallet and transaction data |
| Full blockchain explorer | Solana already has dedicated explorers; recreating one is unnecessary |
| Full ecosystem knowledge base | Requires content ingestion, indexing and ongoing maintenance |
| Social network or community feed | Not necessary to demonstrate the core product |
| Advanced AI research agent | The initial product should work without depending on AI-generated analysis |
| Multi-chain analytics | The initial scope is Solana |
| Notifications and alert infrastructure | Can be introduced after the core analytics workflow is stable |

These are not rejected as future product directions. They are simply not required to prove the initial thesis.

---

## 6. Potential for Growth

The architecture should allow the product to grow beyond the initial hackathon implementation.

### 6.1 Advanced Wallet Intelligence

Expand the wallet feature into a complete wallet research tool.

Potential capabilities:

- Historical wallet performance.
- Realised and unrealised PnL.
- Trading frequency.
- Portfolio composition.
- Token exposure.
- Trading behaviour.
- Wallet-to-wallet comparisons.
- Public wallet profiles.

This could become a dedicated wallet intelligence product.

### 6.2 Ecosystem Intelligence

Expand beyond individual token analytics.

Potential capabilities:

- Protocol and project discovery.
- Sector performance.
- Ecosystem growth metrics.
- New token and pool monitoring.
- Liquidity migration between markets.
- DEX activity comparisons.
- Ecosystem concentration analysis.

The objective would be to understand the health and development of the broader Solana ecosystem.

### 6.3 Market Quality and Risk Intelligence

Develop a dedicated market-quality layer.

Potential metrics:

- Liquidity depth.
- Liquidity concentration across pools.
- Trading volume consistency.
- Price volatility.
- Pool activity deterioration.
- Volume-to-liquidity relationships.
- Historical market-quality comparisons.

This could evolve into a market research tool for assessing how tradeable and liquid different assets actually are.

These metrics must be calculated from available data and clearly documented. They should not be presented as guarantees of token safety.

### 6.4 Research Intelligence

Expand the reporting system into a research and knowledge platform.

Potential capabilities:

- Automated daily ecosystem reports.
- Searchable research archives.
- Natural-language questions about market data.
- AI-assisted token research.
- Research citations linked to underlying data.
- Historical narrative tracking.
- Embedded charts and reports for external publishers.

### 6.5 Multi-Chain Expansion

Once the Solana implementation is stable, support other networks available through CoinGecko's on-chain data infrastructure.

Potential additions include Ethereum, Base, Arbitrum and Polygon.

### 6.6 Developer and Media Tools

Expose selected analytics through:

- Public API endpoints.
- Embeddable charts.
- Shareable market widgets.
- Downloadable research reports.
- Scheduled market reports.
- Data exports.

This could make the platform useful to researchers, analysts, developers and crypto media publishers.

---

## 7. Data and API Strategy

CoinGecko will be the primary market-data and on-chain data provider for the hackathon implementation.

The project must use CoinGecko data meaningfully. It cannot simply display a CoinGecko price in an otherwise unrelated application.

### Primary data requirements

**Market data**

- Token prices.
- Market capitalisation.
- Trading volume.
- Historical price data.
- Market rankings.
- Token metadata.

**On-chain data**

- Solana token information.
- DEX pools.
- Pool liquidity.
- Pool trading activity.
- Recent trades.
- Token and pool market information.

The relevant endpoints will be selected from the official API reference and tested against the complimentary Analyst access.

Important implementation detail: CoinGecko's on-chain API uses GeckoTerminal network identifiers. These are not necessarily the same as CoinGecko asset platform identifiers. The Solana on-chain network identifier is `solana`.

References:

- [CoinGecko API](https://www.coingecko.com/en/api)
- [API Documentation](https://docs.coingecko.com/)
- [Endpoint Overview](https://docs.coingecko.com/reference/endpoint-overview)
- [Querying On-chain Data](https://docs.coingecko.com/docs/querying-onchain-data)
- [Data Delivery Methods](https://docs.coingecko.com/docs/data-delivery-methods)
- [CoinGecko SDK](https://docs.coingecko.com/docs/sdk)

### Data delivery

The initial implementation will use REST API requests for market and historical data.

Polling and caching will be used where appropriate to reduce unnecessary API calls.

WebSocket support can be considered if the final product requires continuous streaming. Webhooks are not required for the MVP.

### API access

The hackathon provides registered builders with complimentary Analyst API access until 31 December 2026.

The access is subject to CoinGecko's terms:

- The key is for this hackathon project.
- It must not be shared, sold or published.
- It must not be used to resell CoinGecko data.
- Rate limits must not be circumvented.
- Access may be revoked if the terms are violated.
- Access ends on 31 December 2026.

The API key must remain server-side and must never be committed to the public repository.

---

## 8. Solana Integration

Solana must be a meaningful part of the product, not a superficial integration added for eligibility.

The MVP will use Solana in two ways:

**1. Solana on-chain market data**

Use CoinGecko's Solana on-chain endpoints to retrieve token, pool, liquidity and trading information.

**2. Solana wallet integration**

Allow users to connect a Solana wallet and sign a message to verify ownership. The verified wallet can be associated with a research profile and personalised watchlist.

No transaction execution or custody functionality is required.

This provides a real Solana user interaction while keeping the product focused on analytics.

---

## 9. Technical Architecture

The application will use a frontend/backend architecture.

### Frontend

A responsive web application containing:

- Ecosystem dashboard.
- Token discovery.
- Token research pages.
- Charts and data visualisations.
- Wallet connection.
- Watchlists.
- Research reports.

**Proposed deployment:** Cloudflare Pages, if appropriate for the chosen frontend framework and build configuration.

### Backend

The backend will handle:

- CoinGecko API requests.
- API key protection.
- Data normalisation.
- Caching.
- Historical data storage where needed.
- Scheduled data collection.
- Report generation.
- User and watchlist management.
- Wallet signature verification.

**Proposed deployment:** VPS.

### Database

A relational database will store:

- User profiles.
- Wallet associations.
- Watchlists.
- Saved research.
- Cached market snapshots.
- Generated reports.
- Historical observations collected by the application.

### Background processing

Scheduled workers will handle:

- Periodic data collection.
- Cache refreshes.
- Historical snapshots.
- Report generation.

The application should avoid unnecessary polling and should respect CoinGecko's rate limits.

### Suggested stack

The exact stack can be finalised during implementation, but a practical direction is:

| Layer | Proposed technology |
|---|---|
| Frontend | Next.js, React, TypeScript |
| Backend | FastAPI or Next.js server-side API |
| Database | PostgreSQL |
| Cache | Redis |
| Charts | Lightweight Charts or a suitable charting library |
| Wallet | Solana Wallet Adapter |
| Market data | CoinGecko API |
| Deployment | VPS + Docker |
| Optional frontend hosting | Cloudflare Pages |
| Reverse proxy | Caddy or Nginx |

The VPS will host the backend, database, cache and background workers. Cloudflare Pages is optional and can host the frontend separately if that provides a simpler deployment model.

---

## 10. AI Integration

AI is not the core product dependency.

The platform should first provide accurate data retrieval, calculations, visualisations and research workflows.

AI can be added as an interface for querying and explaining the data.

Potential future interactions:

- "Which Solana tokens experienced the largest increase in trading volume?"
- "Compare the liquidity of these three tokens."
- "Summarise the market activity of this token over the last seven days."
- "Which sectors are gaining market share?"
- "Generate a research report for this token."

AI-generated claims must be traceable to retrieved data. The system must not fabricate metrics or present unsupported conclusions.

CoinGecko provides several tools that can support development and future AI functionality:

- [AI Integration Overview](https://docs.coingecko.com/ai-integration)
- [CoinGecko MCP Server](https://docs.coingecko.com/ai-integration/mcp-server)
- [CoinGecko Docs MCP](https://docs.coingecko.com/ai-integration/docs-mcp)
- [CoinGecko Agent Skill](https://docs.coingecko.com/ai-integration/agent-skill)

### Development setup commands

Install the CoinGecko Agent Skill:

```bash
npx skills add coingecko/skills -g -y
```

Connect the CoinGecko data MCP server to Claude Code:

```bash
claude mcp add --transport http coingecko https://mcp.pro-api.coingecko.com/mcp
```

Connect the CoinGecko documentation MCP server:

```bash
claude mcp add --transport http coingecko-docs https://docs.coingecko.com/mcp
```

The first command uses the documented `npx skills` installation syntax.

These tools are development aids. The deployed application will access CoinGecko through its own backend integration, not through the developer's local MCP configuration.

---

## 11. Deployment and Operations

The application will be deployed on a VPS.

The deployment should use Docker-based services so the application can be reproduced and maintained consistently.

**Proposed deployment layout:**

- Frontend: Cloudflare Pages or VPS.
- Backend API: VPS.
- PostgreSQL: VPS.
- Redis: VPS.
- Background workers: VPS.
- Reverse proxy: VPS.
- HTTPS: configured for all public application endpoints.

Cloudflare can optionally provide DNS, CDN and frontend hosting.

The backend must not expose the CoinGecko API key to the browser. Secrets will be stored as environment variables on the server.

The public GitHub repository will contain an `.env.example`, but no real credentials.

---

## 12. Hackathon Deliverables

The project must satisfy the Long Tail hackathon submission requirements.

| Requirement | Planned deliverable |
|---|---|
| Live application | Publicly accessible deployed application |
| Public repository | GitHub repository |
| Demo video | Video up to three minutes, publicly viewable |
| README | Installation and setup instructions |
| Environment template | `.env.example` with placeholder values |
| CoinGecko integration | Dedicated explanation of how the API is used |
| Solana integration | Dedicated explanation of how Solana is used |
| Screenshots | Two to four application screenshots or GIFs |
| Attribution | CoinGecko attribution wherever its data is displayed |

The README will also explain the architecture and identify the functionality built during the hackathon period.

The project must be a working implementation, not a slide deck, mock-up or concept video.

It must also be distinct from the provided Builder Kit recipes rather than a reskinned reference implementation.

---

## 13. Project Success Criteria

The MVP will be considered successful when:

1. A user can open the application and understand the current Solana market overview.
2. A user can discover and search for supported Solana tokens.
3. A user can open a token research page and inspect its market data.
4. A user can inspect relevant Solana DEX pools and liquidity information.
5. A user can connect a Solana wallet and verify ownership.
6. A user can save tokens to a personal watchlist.
7. A user can access at least one useful, shareable research report.
8. CoinGecko data is integrated meaningfully and attributed correctly.
9. The application is publicly deployed and usable.
10. The source code and setup instructions are publicly available.

---

## 14. Project Resources

The following resources form the reference material for the project.

### CoinGecko API and documentation

- [CoinGecko API](https://www.coingecko.com/en/api)
- [CoinGecko API Documentation](https://docs.coingecko.com/)
- [Endpoint Overview](https://docs.coingecko.com/reference/endpoint-overview)
- [Querying On-chain Data](https://docs.coingecko.com/docs/querying-onchain-data)
- [Data Delivery Methods](https://docs.coingecko.com/docs/data-delivery-methods)
- [CoinGecko SDK](https://docs.coingecko.com/docs/sdk)

### CoinGecko AI development tools

- [AI Integration](https://docs.coingecko.com/ai-integration)
- [CoinGecko MCP Server](https://docs.coingecko.com/ai-integration/mcp-server)
- [CoinGecko Docs MCP](https://docs.coingecko.com/ai-integration/docs-mcp)
- [CoinGecko Agent Skill](https://docs.coingecko.com/ai-integration/agent-skill)

### Long Tail Builder Kit and reference implementations

- [Long Tail Builder Kit](https://faint-thicket-5vqq.here.now/index.html)
- [Builder Kit Home](https://faint-thicket-5vqq.here.now/)
- [Tokenized Stocks on Solana: RWA Analytics Recipe](https://faint-thicket-5vqq.here.now/recipes/rwa-analytics/)

The RWA Analytics recipe is particularly useful as a technical reference for combining CoinGecko asset data with Solana pool, token and trade information. It should be studied for endpoint usage and implementation patterns, not copied as the project itself.

### CoinGecko learning and case studies

- [CoinGecko API Case Studies](https://www.coingecko.com/en/api/case-studies)
- [CoinGecko API Learning Resources](https://www.coingecko.com/learn/category/api)

### Branding and attribution

- [CoinGecko Attribution Guide](https://brand.coingecko.com/resources/attribution-guide)

The application must follow the attribution guide. Appropriate text attribution includes "Data provided by CoinGecko" or "Powered by CoinGecko API", with the required links and logo treatment where applicable.

---

## 15. Final Product Thesis

Solana Intelligence Desk aims to become a research and intelligence layer for the Solana ecosystem.

Its purpose is not to compete with every existing token tracker, wallet explorer or blockchain analytics platform.

Instead, it brings together the information needed to investigate market activity and understand the ecosystem through a single, connected experience.

The hackathon implementation will focus on three things:

1. **Discovery:** Finding tokens, markets and changes worth investigating.
2. **Intelligence:** Understanding token performance, liquidity and on-chain market activity.
3. **Research:** Turning the available information into useful, understandable and shareable insights.

The initial release will be deliberately narrow. Wallet intelligence, advanced market-quality analysis, automated research and broader ecosystem coverage will remain expansion opportunities.

**The goal is to build a working Solana analytics product with CoinGecko data at its core, meaningful Solana integration and a clear path toward becoming a broader ecosystem intelligence platform.**