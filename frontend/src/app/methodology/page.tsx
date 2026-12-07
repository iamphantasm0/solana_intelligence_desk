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
const H3 = "pt-2 text-[15px] font-semibold";
const P = "text-[13px] leading-relaxed text-muted";
const LIST = "list-disc space-y-1.5 pl-5 text-[13px] text-muted";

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
            <a href="#insights" className="rounded-sm hover:text-fg">
              Insight sentences
            </a>
          </li>
          <li>
            <a href="#wallet-tags" className="rounded-sm hover:text-fg">
              Wallet tags
            </a>
          </li>
          <li>
            <a href="#alerts" className="rounded-sm hover:text-fg">
              Watchlist alerts
            </a>
          </li>
          <li>
            <a href="#co-trading" className="rounded-sm hover:text-fg">
              Seen trading alongside (co-trading)
            </a>
          </li>
          <li>
            <a href="#depth" className="rounded-sm hover:text-fg">
              Exit cost (market depth)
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
          <p className="text-sm text-muted">Methodology v1.3</p>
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

        <section id="insights" className="scroll-mt-24 space-y-4 border-t border-line pt-8">
          <h2 className={H2}>Insight sentences</h2>
          <p className="leading-relaxed text-muted">
            The overview and token pages say what the numbers mean, not only what they are. Every
            sentence comes from a fixed rule with named thresholds; none is generated text. A sentence
            whose inputs are missing is left out, never guessed. Facts state numbers; analysis
            interprets them in neutral words. No sentence uses advice words such as invest, recommend,
            safe, risky or should, and a test checks every sentence against that list.
          </p>

          <h3 className={H3}>One snapshot, one population</h3>
          <ul className={LIST}>
            <li>
              Every overview sentence is computed from one snapshot of the tracked tokens, SOL included, so
              SOL&apos;s change is the same everywhere on the page. If the market part of the snapshot is
              too old, the sentences are left out.
            </li>
            <li>
              <strong className="text-fg">Population:</strong> tracked tokens with market data, a 24h
              change and a 24h volume, minus stable-value tokens unless you switch them on. Every tile counts
              this same set (SOL is shown separately and is excluded from every tile&apos;s token count; its volume still counts in the volume-share figure, which names it), so they quote the same total; a token with no liquidity or volume
              baseline reading stays in the set and simply has no such reading. The page states the count it
              covers and how many tokens were left out for missing data.
            </li>
            <li>
              <strong className="text-fg">Movers:</strong> the population&apos;s tokens other than SOL
              that have a 24h change. The headline, breadth, the SOL comparison and the gain and loss cards
              all count movers, so they quote the same total.
            </li>
          </ul>

          <h3 className={H3}>Stablecoins and other stable-value tokens</h3>
          <p className={P}>
            Stable-value tokens hold a steady price, so they would pull every count toward zero. A token
            is one when CoinGecko lists it in its stablecoins or yield-bearing stablecoins category, or in
            one of its tokenized fund categories: tokenized treasuries, tokenized T-bills, tokenized
            money-market funds, tokenized credit and tokenized private credit. Broader real-world-asset,
            tokenized-stock and gold categories are not used, because those prices move.
          </p>
          <p className={P}>
            Any other token is also a stable-value token when it barely moved: its 24h change within 
            <code className="num text-[12.5px] text-fg">0.5%</code> and its 7-day change within <code className="num text-[12.5px] text-fg">1.5%</code>, at any
            price, with both changes reported. When CoinGecko has no flags at all for a token, a price
            rule applies too: price between $0.95 and $1.50, 7-day change within 1% and 24h change within
            2%. SOL is never counted as a stable-value token.
          </p>

          <h3 className={H3}>Headline and subline</h3>
          <p className={P}>
            SOL&apos;s 24h change below <code className="num text-[12.5px] text-fg">−0.5%</code> is a down day, above <code className="num text-[12.5px] text-fg">+0.5%</code> an up
            day, otherwise flat. A token fell or rose when its own change passes the same 0.5% line. On a
            down day the headline counts how many tracked tokens fell with SOL (&quot;but only …&quot;
            when fewer than half did); an up day mirrors it. The subline gives the median move and how many
            tokens traded at least twice their usual daily volume, or that volume surged across the market.
          </p>

          <h3 className={H3}>At a glance</h3>
          <ul className={LIST}>
            <li>
              <strong className="text-fg">Breadth:</strong> at least 70% down reads &quot;Broad
              decline&quot;, at least 70% up &quot;Broad rally&quot;, at least 55% &quot;Most tokens
              fell&quot; or &quot;rose&quot;, otherwise &quot;Mixed day&quot;.
            </li>
            <li>
              <strong className="text-fg">Concentration:</strong> the top five tokens&apos; share of
              24h volume. At least 60% &quot;Trading concentrated&quot;, at least 40% &quot;fairly
              concentrated&quot;, otherwise &quot;spread out&quot;. The line under it splits volume into
              the leader, the next four and the rest, in whole percentages that add up to 100. A leader is
              said to take a share &quot;alone&quot; only from 40%; below that it &quot;took the largest
              share&quot;.
            </li>
            <li>
              <strong className="text-fg">Unusual activity:</strong> volume vs median of <code className="num text-[12.5px] text-fg">1.0</code> or
              more on at least <code className="num text-[12.5px] text-fg">$100,000</code> of 24h volume. A <em>thin market</em> has a known
              on-chain liquidity under <code className="num text-[12.5px] text-fg">$250,000</code>; a token with no liquidity
              figure, and SOL, are never flagged. Volume <em>surged across the market</em> when at least
              three tokens are unusual and they are at least 40% of the tokens with a volume baseline, or SOL
              itself is unusual. Then the tile says so first, and a <em>standout</em> is a token at
              least twice SOL&apos;s multiple (or, without one, the median multiple).
            </li>
            <li>
              <strong className="text-fg">Liquidity depth:</strong> deep means more than{" "}
              <code className="num text-[12.5px] text-fg">$1,000,000</code> of on-chain liquidity. The figure is the median.
            </li>
          </ul>

          <h3 className={H3}>Did tokens follow SOL?</h3>
          <p className={P}>
            For each mover, its 24h change minus SOL&apos;s. Within <code className="num text-[12.5px] text-fg">2.0</code> points it moved with
            SOL; above or below that it joins the group either side. At least 60% with SOL reads
            &quot;Mostly, yes.&quot;, at least 30% &quot;Partly.&quot;, otherwise &quot;Mostly
            not.&quot; The group names follow the day: &quot;Fell further than SOL&quot; and &quot;Held up
            better than SOL&quot; on a down day, &quot;Lagged SOL&quot; and &quot;Rose more than SOL&quot; on
            an up day, &quot;Underperformed&quot; and &quot;Outperformed&quot; on a flat one.
          </p>

          <h3 className={H3}>Sections and cards</h3>
          <ul className={LIST}>
            <li>
              <strong className="text-fg">Trending pools:</strong> a pool is <em>new</em> when it was
              created at most 7 days before the data time, and a <em>thin pool</em> when its 24h volume is
              at least 20× its reserves.
            </li>
            <li>
              <strong className="text-fg">SOL volume:</strong> bands on volume vs median: <code className="num text-[12.5px] text-fg">1.0</code>{" "}
              or more far busier, <code className="num text-[12.5px] text-fg">0.25</code> or more busier, above <code className="num text-[12.5px] text-fg">−0.25</code> about normal,
              otherwise quieter.
            </li>
            <li>
              <strong className="text-fg">Biggest gain and loss:</strong> movers above +5% and below
              −10%.
            </li>
            <li>
              <strong className="text-fg">Buys against sells:</strong> summed buys over sells across the
              trending pools. <code className="num text-[12.5px] text-fg">1.1</code> or more &quot;Buys outnumbered sells&quot;,{" "}
              <code className="num text-[12.5px] text-fg">0.91</code> or less &quot;Sells outnumbered buys&quot;, otherwise about even.
            </li>
          </ul>

          <h3 className={H3}>Token page: the read</h3>
          <ol className="list-decimal space-y-1.5 pl-5 text-[13px] text-muted">
            <li>
              <strong className="text-fg">Price against SOL</strong> (fact): the token&apos;s 24h and
              7-day change and the gap to SOL in points; under 1 point reads &quot;in line with SOL&quot;.
              When today and the week share a relation they are said once (&quot;in line with SOL both
              today and over the week&quot;); otherwise the two are contrasted with &quot;but&quot;.
            </li>
            <li>
              <strong className="text-fg">Volume against usual</strong> (analysis): the bands above.
            </li>
            <li>
              <strong className="text-fg">Top pool</strong> (analysis): the top pool&apos;s share of
              liquidity against its share of DEX volume (its 24h volume over the token&apos;s DEX volume
              across all pools, the figure the Top pool share card shows), more than 10 points apart or similar.
            </li>
            <li>
              <strong className="text-fg">DEX share</strong> (analysis): Solana DEX volume over
              all-market volume. Under 25% &quot;Only …&quot;, under 60% &quot;About …&quot;, otherwise
              &quot;Most …&quot;.
            </li>
          </ol>
          <p className={P}>
            The lines under the big figures rank the token among the other tracked tokens, stable-value tokens left out
            (&quot;Fell more than 55 of 62 other tracked tokens&quot;, &quot;9th largest of 66 tracked
            tokens&quot;). At either end the count gives way to plain words (&quot;Rose more than any other
            tracked token (57 others)&quot;, &quot;Largest of 61 tracked tokens&quot;). Tokens outside the tracked set
            have no rank lines.
          </p>

          <h3 className={H3}>Reports</h3>
          <p className={P}>
            Reports built from methodology 1.2 start with a Summary section: the token&apos;s read at
            build time. Earlier reports are never rewritten and keep their original sections.
          </p>
        </section>

        <section id="wallet-tags" className="scroll-mt-24 space-y-3 border-t border-line pt-8">
          <h2 className={H2}>Wallet tags</h2>
          <p className="text-[15px] leading-relaxed">
            Tags describe what a wallet&apos;s recent trades show. They do not say who the wallet is and
            are not a score, a rating or a prediction. Each is <AnalysisChip /> of CoinGecko wallet
            trades from the last 7 days, is deterministic, and cites the transaction hashes behind it
            (at most 10, most recent first). A wallet can carry several tags.
          </p>
          <ul className="list-disc space-y-1.5 pl-5 text-[13px] leading-relaxed">
            <li><b>accumulator</b>: net USD bought minus sold for one token is at least +$1,000, with at least 2 buys.</li>
            <li><b>distributor</b>: net USD sold minus bought for one token is at least $1,000, with at least 2 sells.</li>
            <li><b>frequent_trader</b>: at least 50 trades in 7 days.</li>
            <li><b>large_trader</b>: median trade of at least $10,000.</li>
            <li><b>early_entrant</b>: the wallet&apos;s first buy of a token came within 24 hours of the token&apos;s top pool being created.</li>
          </ul>
          <p className="text-[13px] leading-relaxed text-muted">
            Coverage is limited: CoinGecko returns the last 7 days of a wallet&apos;s trades and only the
            first page of 100 rows. early_entrant is only evaluated when the top pool was created inside
            the observed window; when the page is full, the window starts at the earliest trade seen.
            Outside it there is no tag, which does not mean the wallet was not early. CoinGecko PnL is
            not used for tags.
          </p>
          <p className="text-[13px] leading-relaxed text-muted">
            CoinGecko PnL totals are shown as given, except when a total is larger than $1 billion. That
            happens for program, vault and pooled addresses, so SID hides the PnL for that address and
            says why. A single token&apos;s figures above the same limit are left out of the table.
          </p>
        </section>

        <section id="alerts" className="scroll-mt-24 space-y-3 border-t border-line pt-8">
          <h2 className={H2}>Watchlist alerts</h2>
          <p className="text-[15px] leading-relaxed">
            &ldquo;Recent changes&rdquo; on the watchlist page lists alerts for tokens a signed-in wallet
            has starred. An alert is a stored fact about a change, not a signal. Alerts use only data
            the scheduled jobs already stored, so they make no CoinGecko calls of their own.
          </p>
          <p className="text-[15px] leading-relaxed">
            Alerts cover tokens SID refreshes on a schedule: the tracked set and the most-watched tokens
            (the 10 most-starred tokens outside the tracked set, across all users). A starred token
            outside that group is not evaluated. A newly added token needs at least 3 complete days of
            volume history before the volume rule can apply, and about a day of liquidity history
            (a snapshot 20 to 28 hours old) before the liquidity rule can.
          </p>
          <ul className="list-disc space-y-1.5 pl-5 text-[13px] leading-relaxed">
            <li><b>Volume surge</b>: 24-hour volume is at least 2× the usual day (volume vs median of 1.0 or more, as defined above).</li>
            <li><b>Liquidity drop</b>: total pool liquidity CoinGecko reports is down 20% or more compared with the snapshot nearest 24 hours ago. Only snapshots 20 to 28 hours old count; with none there is no claim.</li>
          </ul>
          <p className="text-[13px] leading-relaxed text-muted">
            Each alert is stored as an append-only observation. The same alert for the same token is not
            written again within 6 hours. An alert sentence states numbers only, with no verdict and no
            advice.
          </p>
        </section>

        <section id="co-trading" className="scroll-mt-24 space-y-3 border-t border-line pt-8">
          <h2 className={H2}>Seen trading alongside (co-trading)</h2>
          <p className="text-[15px] leading-relaxed">
            A wallet profile can list other wallets that traded the same tokens at nearly the same
            time. Two wallets are paired when, in the last 30 days of trades stored here, they traded the
            same token within 10 minutes of each other (plus or minus) on 3 or more different tokens.
            The list shows the top 10 pairs, ordered by shared tokens, then paired trades.
          </p>
          <p className="text-[13px] leading-relaxed text-muted">
            <strong className="text-fg">Co-timing is not common ownership.</strong> Wallets can trade
            together because they react to the same news, use the same venue or follow the same signal.
            The list says nothing about who controls a wallet or whether wallets are linked. Coverage is
            partial: it only includes trades already stored, so a wallet with few stored trades shows few
            pairs.
          </p>
        </section>

        <section id="depth" className="scroll-mt-24 space-y-3 border-t border-line pt-8">
          <h2 className={H2}>Exit cost (market depth)</h2>
          <p className="text-[15px] leading-relaxed">
            &ldquo;What would selling it return?&rdquo; on a token page asks how much a sale of a given
            size would return now, and what it would cost, all in: its exit cost. It is market-depth research: there is no wallet input, no swap and no
            transaction. Standard sizes are $100, $1,000, $10,000 and $50,000, or a custom size from $10
            to $1,000,000.
          </p>
          <ul className="list-disc space-y-1.5 pl-5 text-[13px] leading-relaxed">
            <li><b>Pool model</b>: for the largest pool on a constant-product DEX (Raydium, PumpSwap) the sale is computed with x &times; y = k, with the fee taken from the input first. Other DEXes show &ldquo;Pool type not modelled&rdquo; rather than a guess.</li>
            <li><b>Jupiter quote</b>: Jupiter is asked for a price quote only, against USDC, for the same sizes. It is labelled &ldquo;Quote by Jupiter&rdquo; and is an estimate, not a guaranteed fill. It can differ from the pool model because Jupiter may route through several venues.</li>
            <li><b>Headline figures</b>: the $1K and $10K cards lead with the pool model on CoinGecko reserves, with Jupiter&apos;s quote beside it as a cross-check. Where the pool type is not modelled or has no reserve data, Jupiter&apos;s quote stands in and the card says why.</li>
            <li><b>Exit cost (all-in cost)</b>: the shortfall of what a sale returns against its value at the token&apos;s CoinGecko price before the sale, including curve slippage, fees and any gap between the pool&apos;s price and CoinGecko&apos;s. So &ldquo;returns about&rdquo; equals the size less the exit cost, for the pool model and Jupiter&apos;s quote alike. It is a number, not a rating.</li>
          </ul>
          <p className="text-[13px] leading-relaxed text-muted">
            When a part has no number (no route found, pool type not modelled, quote unavailable), the
            page shows a status instead of a figure. Each part fails on its own. The page gives no
            verdict and no advice.
          </p>
        </section>

        <section id="changelog" className="scroll-mt-24 space-y-3 border-t border-line pt-8">
          <h2 className={H2}>Changelog</h2>
          <ul className="list-disc space-y-1.5 pl-5 text-[13px] text-muted">
            <li>1.3: wallet behaviour tags (accumulator, distributor, frequent_trader, large_trader, early_entrant) from a wallet&apos;s 7-day trades</li>
            <li>1.2: insight sentences on the overview and token pages; stablecoin and stable-value flags; reports gain a Summary section (schema version 2)</li>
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
