import type { Metadata } from "next";
import { AnalysisChip } from "@/components/data/AnalysisChip";
import { CoinGeckoAttribution } from "@/components/attribution/CoinGeckoAttribution";

export const metadata: Metadata = {
  title: "Methodology",
  description:
    "How Solana Intelligence Desk computes its indicators, where the data comes from and how fresh it is.",
};

type Indicator = {
  id: string;
  title: string;
  definition: string;
  inputs: string;
  source: string;
  nulls: { code: string; meaning: string }[];
  note?: string;
};

const INDICATORS: Indicator[] = [
  {
    id: "volume_vs_median",
    title: "Volume vs median",
    definition:
      "24-hour volume divided by the median daily volume of the last 7 complete UTC days, minus 1. A value of 1.0 means today is double the typical day. Volume is flagged as unusual when the value is at least 1.0 and 24-hour volume is at least $100,000.",
    inputs:
      "Listed tokens: CoinGecko 24-hour volume against CoinGecko daily volumes from the chart history. Unlisted tokens: the pinned top pool's 24-hour volume against that same pool's complete daily candles.",
    source:
      "Listed tokens use CoinGecko aggregate volume across all markets. Unlisted tokens use on-chain volume of the top DEX pool. The two are never compared with each other, and the page says which one applies.",
    nulls: [
      { code: "insufficient_history", meaning: "fewer than 3 days of history exist" },
      { code: "zero_baseline", meaning: "the median daily volume is zero" },
      {
        code: "baseline_too_low",
        meaning: "the 7-day median volume is below $10,000, so a ratio would be misleading",
      },
      { code: "baseline_stale", meaning: "the history is too old to trust" },
      {
        code: "top_pool_changed",
        meaning: "the pinned pool is no longer the top pool, so the baseline resets",
      },
    ],
    note:
      "On-chain volume is far below the aggregate (for example JUP at $3.5M on-chain against $42.7M aggregate), which is why values are never compared across sources. See the daily volume rules below for how each day is counted.",
  },
  {
    id: "dex_volume_to_liquidity",
    title: "DEX volume to liquidity",
    definition:
      "24-hour DEX volume divided by DEX liquidity, both measured across all of the token's pools. A high ratio means the same liquidity is turning over often.",
    inputs: "Token-level on-chain 24-hour volume and total reserve in USD.",
    source:
      "GeckoTerminal on-chain data (CoinGecko API). CoinGecko aggregate volume is never divided by DEX liquidity.",
    nulls: [{ code: "no_liquidity", meaning: "no liquidity is reported for the token" }],
  },
  {
    id: "top_pool_share",
    title: "Top pool share",
    definition:
      "The largest pool's reserves divided by the sum of reserves across the token's pools. A share near 100% means liquidity sits in one pool.",
    inputs: "Reserves of each pool listed for the token.",
    source:
      "GeckoTerminal on-chain data (CoinGecko API). Available on token pages and reports only, because list views carry a single pool.",
    nulls: [{ code: "no_pools", meaning: "no pools were found for the token" }],
  },
  {
    id: "buy_sell_ratio",
    title: "Buy to sell ratio",
    definition:
      "24-hour buy transactions divided by sell transactions, summed over the token's pools and counted from the token's side of each trade.",
    inputs: "Buy and sell counts of each pool listed for the token.",
    source:
      "GeckoTerminal on-chain data (CoinGecko API). Available on token pages and reports only.",
    nulls: [{ code: "no_sells", meaning: "there were no sells in the last 24 hours" }],
  },
];

const LABEL = "text-xs font-medium text-muted";
const H2 = "font-serif text-[28px] leading-[1.12] sm:text-[32px]";

export default function MethodologyPage() {
  return (
    <div className="grid gap-10 pt-8 sm:pt-11 lg:grid-cols-[14rem_minmax(0,1fr)]">
      <aside className="lg:sticky lg:top-24 lg:self-start">
        <p className="text-sm font-semibold">On this page</p>
        <ul className="mt-2 space-y-1 text-[13px] text-muted">
          {INDICATORS.map((i) => (
            <li key={i.id}>
              <a href={`#${i.id}`} className="rounded-sm hover:text-fg">
                {i.title}
              </a>
            </li>
          ))}
          <li>
            <a href="#daily-volumes" className="rounded-sm hover:text-fg">
              How daily volumes are counted
            </a>
          </li>
          <li>
            <a href="#thresholds" className="rounded-sm hover:text-fg">
              Thresholds
            </a>
          </li>
          <li>
            <a href="#sol" className="rounded-sm hover:text-fg">
              The SOL base asset
            </a>
          </li>
          <li>
            <a href="#sources" className="rounded-sm hover:text-fg">
              Data sources and freshness
            </a>
          </li>
          <li>
            <a href="#disclaimer" className="rounded-sm hover:text-fg">
              Not financial advice
            </a>
          </li>
        </ul>
      </aside>

      <article className="max-w-[68ch] space-y-12">
        <header className="space-y-3">
          <h1 className="font-serif text-[40px] leading-[1.05] sm:text-[54px]">Methodology</h1>
          <p className="text-sm text-muted">Methodology v1.1</p>
          <p className="text-[15.5px] leading-relaxed">
            Each indicator below is <AnalysisChip /> of public market data. It describes
            how a token&apos;s trading behaves. It is not a safety rating, a prediction
            or a recommendation. When an input is missing the value shows as a dash and
            the reason is available on hover, never a guess.
          </p>
        </header>

        {INDICATORS.map((i) => (
          <section key={i.id} id={i.id} className="scroll-mt-24 space-y-3">
            <h2 className={H2}>{i.title}</h2>
            <p className="text-[15px] leading-relaxed">{i.definition}</p>
            <dl className="space-y-3 text-[13px]">
              <div>
                <dt className={LABEL}>Inputs</dt>
                <dd className="mt-0.5 text-muted">{i.inputs}</dd>
              </div>
              <div>
                <dt className={LABEL}>Source</dt>
                <dd className="mt-0.5 text-muted">{i.source}</dd>
              </div>
              <div>
                <dt className={LABEL}>Shows a dash when</dt>
                <dd className="mt-0.5">
                  <ul className="space-y-0.5 text-muted">
                    {i.nulls.map((n) => (
                      <li key={n.code}>
                        <code className="num text-[12.5px] text-fg">{n.code}</code>: {n.meaning}
                      </li>
                    ))}
                    <li>
                      <code className="num text-[12.5px] text-fg">not_meaningful_for_base_asset</code>: the
                      token is SOL or wrapped SOL
                    </li>
                  </ul>
                </dd>
              </div>
            </dl>
            {i.note && <p className="text-[13px] text-muted">{i.note}</p>}
          </section>
        ))}

        <section id="daily-volumes" className="scroll-mt-24 space-y-3 border-t border-line pt-8">
          <h2 className={H2}>How daily volumes are counted</h2>
          <p className="leading-relaxed text-muted">
            The median uses complete UTC days only, and each token uses one source for
            both sides of the comparison (the single-source rule).
          </p>
          <ul className="list-disc space-y-1.5 pl-5 text-[13px] text-muted">
            <li>
              <strong className="text-fg">CoinGecko tokens.</strong> Daily history is read
              from CoinGecko&apos;s 8-day daily chart. Its points sit at 00:00 UTC, plus a
              final live point which is dropped. A point at 00:00 on day D is the rolling
              24-hour volume ending then, so it is counted as day D minus 1. The last 7
              complete days are kept.
            </li>
            <li>
              <strong className="text-fg">On-chain-only tokens.</strong> Daily candles come
              from the pinned top pool, newest first. The first candle is the current
              partial day and is dropped. A candle&apos;s timestamp is its day start. If the
              top pool changes, the history restarts and the value shows a dash until
              enough new days exist.
            </li>
            <li>
              <strong className="text-fg">Freshness.</strong> History is rebuilt daily at
              00:30 UTC. If the newest day is more than 2 days old the value shows a dash
              rather than an out-of-date comparison.
            </li>
          </ul>
        </section>

        <section id="thresholds" className="scroll-mt-24 space-y-3 border-t border-line pt-8">
          <h2 className={H2}>Thresholds</h2>
          <ul className="list-disc space-y-1.5 pl-5 text-[13px] text-muted">
            <li>
              <strong className="text-fg">Unusual volume:</strong> volume vs median of{" "}
              <code className="num text-[12.5px] text-fg">1.0</code> or more (at least double the median) and
              24-hour volume of at least <code className="num text-[12.5px] text-fg">$100,000</code>.
            </li>
            <li>
              <strong className="text-fg">Gainers and losers:</strong> on-chain liquidity of
              at least <code className="num text-[12.5px] text-fg">$50,000</code>.
            </li>
            <li>
              <strong className="text-fg">Minimum history:</strong> 3 complete days.
            </li>
            <li>
              <strong className="text-fg">Volume baseline floor:</strong> the 7-day median
              must be at least <code className="num text-[12.5px] text-fg">$10,000</code>. Below it, volume vs
              median shows a dash, because a ratio over a near-zero baseline is meaningless.
            </li>
          </ul>
        </section>

        <section id="changelog" className="scroll-mt-24 space-y-3 border-t border-line pt-8">
          <h2 className={H2}>Changelog</h2>
          <ul className="list-disc space-y-1.5 pl-5 text-[13px] text-muted">
            <li>1.1: volume vs median requires a 7-day median of at least $10k</li>
            <li>1.0: first release</li>
          </ul>
        </section>

        <section id="sol" className="scroll-mt-24 space-y-3 border-t border-line pt-8">
          <h2 className={H2}>The SOL base asset</h2>
          <p className="leading-relaxed text-muted">
            On-chain indicators are not computed for SOL or wrapped SOL (mint{" "}
            <code className="num text-[12.5px] text-fg">So11…1112</code>). SOL is the quote side of most
            pools, and its on-chain top pool and reserves are polluted by spam pools.
            The three on-chain indicators show &ldquo;not meaningful&rdquo; for it, while its
            volume vs median is still computed from the CoinGecko aggregate.
          </p>
        </section>

        <section id="sources" className="scroll-mt-24 space-y-3 border-t border-line pt-8">
          <h2 className={H2}>Data sources and freshness</h2>
          <p className="leading-relaxed text-muted">
            Market data comes from CoinGecko. On-chain pool data comes from GeckoTerminal,
            which is part of the CoinGecko API. The browser never talks to CoinGecko
            directly: this site&apos;s servers fetch, normalise and cache the data.
          </p>
          <p className="leading-relaxed text-muted">
            Every page shows an &ldquo;as of&rdquo; time in UTC. Data is refreshed in the
            background and cached for short periods, so a page can lag the live market by
            a minute or more. If CoinGecko is unreachable we keep serving the last good
            values for a limited time and mark them <strong className="text-fg">Stale</strong>.
            Each kind of data has a maximum stale age. Past it, we stop showing the
            numbers and say the data is temporarily unavailable, rather than present old
            figures as current.
          </p>
          <CoinGeckoAttribution variant="inline" onchain />
        </section>

        <section id="disclaimer" className="scroll-mt-24 space-y-3 border-t border-line pt-8">
          <h2 className={H2}>Not financial advice</h2>
          <p className="leading-relaxed text-muted">
            This site is research tooling. Nothing on it is investment advice, an offer
            or a solicitation. Token markets are volatile and low-liquidity tokens can
            move or disappear quickly. Do your own research.
          </p>
        </section>
      </article>
    </div>
  );
}
