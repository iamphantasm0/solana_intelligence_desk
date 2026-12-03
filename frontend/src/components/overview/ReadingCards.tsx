import type { ComponentProps, ReactNode } from "react";
import { Unavailable } from "@/components/data/Unavailable";
import { TokenSparkline } from "@/components/token/TokenSparkline";
import { cardClass } from "@/components/ui/Card";
import { Takeaway } from "@/components/ui/Takeaway";
import { BarNames, LegendKey, MiniBars, type Tone } from "@/components/ui/viz";
import type { CardId, CardTakeaway, OverviewInsights, Section, TokenRow } from "@/lib/api/types";
import { formatNumber, formatPct, formatRatio, formatShare, formatUsd, formatVsMedian } from "@/lib/format";
import { cn } from "@/lib/cn";
import { ReadingFilter } from "./ReadingFilter";

type CardBody = { figure: ReactNode; sub?: ReactNode; viz?: ReactNode; bleed?: boolean };
type CardSpec = {
  id: CardId;
  k: "market" | "onchain";
  label: string;
  source: "CoinGecko" | "GeckoTerminal";
  body: CardBody | null;
};

const pct = (n: number | null | undefined) => formatPct(n, { sign: true, digits: 1 });
const times = (n: number) => `${n.toFixed(1)}×`;
/** MiniBars fills its box, so give it a fixed-height one. */
const Bars = (props: ComponentProps<typeof MiniBars> & { height: number }) => (
  <div style={{ height: props.height }}>
    <MiniBars {...props} />
  </div>
);
const Unit = ({ children }: { children: ReactNode }) => <span className="text-[17px] text-muted">{children}</span>;
const Legend = ({ items }: { items: [Tone, string][] }) => (
  <p className="mt-1.5 flex flex-wrap gap-x-3.5 text-xs text-muted">
    {items.map(([t, l]) => (
      <span key={l}>
        <LegendKey tone={t} shape="dot" />
        {l}
      </span>
    ))}
  </p>
);

/** Counts of changes in 2-point bins (wider bins when the spread is large), for the 24h histogram. */
export function histogram(values: number[]): { start: number; width: number; counts: number[] } {
  if (values.length === 0) return { start: 0, width: 2, counts: [] };
  const lo0 = Math.min(...values);
  const hi0 = Math.max(...values);
  let width = 2;
  while ((hi0 - lo0) / width > 24) width *= 2;
  const start = Math.floor(lo0 / width) * width;
  const n = Math.max(1, Math.floor((hi0 - start) / width) + 1);
  const counts = new Array<number>(n).fill(0);
  for (const v of values) counts[Math.min(n - 1, Math.floor((v - start) / width))] += 1;
  return { start, width, counts };
}

function moverCard(rows: TokenRow[] | null | undefined, dir: "up" | "down"): CardBody | null {
  const list = (rows ?? []).filter((t) => t.market?.change_24h_pct != null).slice(0, 5);
  if (list.length === 0) return null;
  const [first, ...rest] = list;
  const ch = (t: TokenRow) => t.market!.change_24h_pct!;
  return {
    figure: (
      <>
        {first.symbol} <span className={dir === "up" ? "text-up" : "text-down"}>{pct(ch(first))}</span>
      </>
    ),
    sub: rest.length ? `Next: ${rest.slice(0, 2).map((t) => `${t.symbol} ${pct(ch(t))}`).join(", ")}` : undefined,
    viz: (
      <>
        <Bars
          values={list.map((t) => (dir === "up" ? ch(t) : -ch(t)))}
          tone={dir}
          titles={list.map((t) => `${t.symbol} ${pct(ch(t))}`)}
          height={66}
          maxBarWidth={44}
        />
        <BarNames names={list.map((t) => t.symbol)} />
      </>
    ),
  };
}

/** The nine reading cards, in the mockup's order, with each takeaway placed by its card id. */
export function buildCards({
  insights,
  sol,
  gainers,
  losers,
}: {
  insights: OverviewInsights | null | undefined;
  sol: TokenRow | null | undefined;
  gainers: TokenRow[] | null | undefined;
  losers: TokenRow[] | null | undefined;
}): CardSpec[] {
  const g = insights?.glance;
  const m = sol?.market;
  const vvm = sol?.indicators?.volume_vs_median?.value;
  const breadth = g?.breadth;
  const rel = insights?.sol_relative;
  const un = insights?.unusual;
  const unBars = (un?.rows ?? []).slice(0, 12);
  const pools = insights?.pools;
  const liq = g?.liquidity;

  const hist = histogram(rel?.rows.map((r) => r.change_24h_pct) ?? []);
  const poolRows = (pools?.rows ?? []).slice().sort((a, b) => (b.volume_24h_usd ?? 0) - (a.volume_24h_usd ?? 0));
  const poolVol = poolRows.reduce((s, p) => s + (p.volume_24h_usd ?? 0), 0);
  const counted = poolRows.filter((p) => p.buys_24h != null && p.sells_24h != null);
  const buys = counted.reduce((s, p) => s + (p.buys_24h ?? 0), 0);
  const sells = counted.reduce((s, p) => s + (p.sells_24h ?? 0), 0);
  const liqRows = (liq?.rows ?? []).slice().sort((a, b) => b.liquidity_usd - a.liquidity_usd);
  const liqSum = liqRows.reduce((s, r) => s + r.liquidity_usd, 0);

  return [
    {
      id: "sol_price",
      k: "market",
      label: "SOL price, 7 days",
      source: "CoinGecko",
      body:
        sol && m?.price_usd != null
          ? {
              figure: formatUsd(m.price_usd),
              sub: [m.change_24h_pct != null && `${pct(m.change_24h_pct)} 24h`, m.change_7d_pct != null && `${pct(m.change_7d_pct)} 7d`].filter(Boolean).join(", ") || undefined,
              viz: <TokenSparkline mint={sol.mint} field="prices" tone="auto" />,
              bleed: true,
            }
          : null,
    },
    {
      id: "sol_volume",
      k: "market",
      label: "SOL 24h volume, all markets",
      source: "CoinGecko",
      body:
        sol && m?.volume_24h_usd != null
          ? {
              figure: formatUsd(m.volume_24h_usd),
              sub: vvm != null ? formatVsMedian(vvm) : undefined,
              viz: <TokenSparkline mint={sol.mint} field="volumes" />,
              bleed: true,
            }
          : null,
    },
    {
      id: "change_24h",
      k: "market",
      label: breadth ? `24h change, ${breadth.n} ${breadth.n === 1 ? "token" : "tokens"}` : "24h change",
      source: "CoinGecko",
      body: breadth
        ? {
            figure: (
              <>
                {breadth.up}
                <Unit> up / </Unit>
                {breadth.down}
                <Unit> down</Unit>
              </>
            ),
            sub: breadth.median_change_24h_pct != null ? `Median ${pct(breadth.median_change_24h_pct)}` : undefined,
            viz:
              hist.counts.length > 0 ? (
                <>
                  <Bars
                    values={hist.counts}
                    tones={hist.counts.map((_, i) => (hist.start + i * hist.width < 0 ? "down" : "up"))}
                    titles={hist.counts.map((c, i) => {
                      const a = hist.start + i * hist.width;
                      return `${formatPct(a, { sign: true, digits: 0 })} to ${formatPct(a + hist.width, { sign: true, digits: 0 })}: ${c} ${c === 1 ? "token" : "tokens"}`;
                    })}
                    label={`Histogram of 24h change in ${hist.width}-point bins`}
                    height={80}
                    gap={3}
                  />
                  <Legend items={[["down", "Fell"], ["up", "Rose"]]} />
                </>
              ) : undefined,
          }
        : null,
    },
    {
      id: "unusual_volume",
      k: "market",
      label: "Volume 2× or more its 7-day median",
      source: "CoinGecko",
      body: un
        ? {
            figure: (
              <>
                {un.n}
                <Unit> {un.n === 1 ? "token" : "tokens"}</Unit>
              </>
            ),
            sub: un.rows[0] ? `${un.rows[0].symbol} leads at ${times(un.rows[0].multiple)}` : `Of ${un.base} with a volume baseline`,
            viz:
              un.rows.length > 0 ? (
                <>
                  <Bars
                    values={unBars.map((r) => r.multiple)}
                    tones={unBars.map((r) => (r.stablecoin ? "mid" : "series"))}
                    hollow={unBars.map((r) => r.thin_market)}
                    titles={unBars.map((r) => `${r.symbol} ${times(r.multiple)}${r.thin_market ? ", thin market" : ""}`)}
                    height={66}
                    maxBarWidth={44}
                  />
                  <BarNames names={unBars.map((r) => r.symbol.slice(0, 6))} />
                  {(unBars.some((r) => r.stablecoin) || unBars.some((r) => r.thin_market)) && (
                    <Legend
                      items={[
                        ["series", "Token"],
                        ...(unBars.some((r) => r.stablecoin) ? ([["mid", "Stable value"]] as [Tone, string][]) : []),
                        ...(unBars.some((r) => r.thin_market) ? ([["dim", "Hollow: thin market"]] as [Tone, string][]) : []),
                      ]}
                    />
                  )}
                </>
              ) : undefined,
          }
        : null,
    },
    { id: "biggest_gain", k: "market", label: "Biggest 24h gain", source: "CoinGecko", body: moverCard(gainers, "up") },
    { id: "biggest_loss", k: "market", label: "Biggest 24h loss", source: "CoinGecko", body: moverCard(losers, "down") },
    {
      id: "trending_volume",
      k: "onchain",
      label: "Trending pools, 24h volume",
      source: "GeckoTerminal",
      body:
        poolRows.length > 0
          ? {
              figure: formatUsd(poolVol),
              sub: `Across the top ${poolRows.length} trending pools; ${poolRows[0].name ?? "the first"} leads`,
              viz: (
                <>
                  <Bars
                    values={poolRows.map((p) => p.volume_24h_usd ?? 0)}
                    tones={poolRows.map((p) => (p.new_pool ? "series" : "mid"))}
                    titles={poolRows.map((p) => `${p.name ?? p.address}: ${formatUsd(p.volume_24h_usd)}${p.new_pool ? ", new" : ""}`)}
                    height={80}
                  />
                  <Legend items={[["series", "Opened in the last 7 days"], ["mid", "Older"]]} />
                </>
              ),
            }
          : null,
    },
    {
      id: "trending_buys_sells",
      k: "onchain",
      label: "Trending pools, buys against sells",
      source: "GeckoTerminal",
      body:
        sells > 0
          ? {
              figure: (
                <>
                  {formatRatio(buys / sells)}
                  <Unit> buys per sell</Unit>
                </>
              ),
              sub: `${formatNumber(buys)} buys, ${formatNumber(sells)} sells in 24h`,
              viz: (
                <>
                  <Bars
                    values={counted.flatMap((p) => [p.buys_24h ?? 0, -(p.sells_24h ?? 0)])}
                    tones={counted.flatMap(() => ["up", "down"] as Tone[])}
                    titles={counted.flatMap((p) => [
                      `${p.name ?? p.address}: ${formatNumber(p.buys_24h)} buys`,
                      `${p.name ?? p.address}: ${formatNumber(p.sells_24h)} sells`,
                    ])}
                    height={80}
                    gap={2}
                  />
                  <Legend items={[["up", "Buys"], ["down", "Sells"]]} />
                </>
              ),
            }
          : null,
    },
    {
      id: "dex_liquidity",
      k: "onchain",
      label: "DEX liquidity, tracked tokens",
      source: "GeckoTerminal",
      body:
        liqRows.length > 0 && liqSum > 0
          ? {
              figure: formatUsd(liqSum),
              sub:
                liqRows.length > 1
                  ? `${liqRows[0].symbol} and ${liqRows[1].symbol} hold ${formatShare((liqRows[0].liquidity_usd + liqRows[1].liquidity_usd) / liqSum)}`
                  : `All in ${liqRows[0].symbol}`,
              viz: (
                <Bars
                  values={liqRows.slice(0, 16).map((r) => r.liquidity_usd)}
                  titles={liqRows.slice(0, 16).map((r) => `${r.symbol}: ${formatUsd(r.liquidity_usd)}`)}
                  height={80}
                  gap={5}
                />
              ),
            }
          : null,
    },
  ];
}

function ReadingCard({ spec, takeaway }: { spec: CardSpec; takeaway?: CardTakeaway }) {
  const b = spec.body;
  return (
    <article
      data-card={spec.id}
      data-k={spec.k}
      aria-label={spec.label}
      className={cn(cardClass, "flex min-h-[270px] flex-col overflow-hidden px-[18px] pt-4")}
    >
      <div className="flex justify-between gap-2.5 text-[13px] text-muted">
        <h3 className="font-normal">{spec.label}</h3>
        <span>{spec.source}</span>
      </div>
      {takeaway && (
        <Takeaway kind={takeaway.statement.kind} className="mt-2">
          {takeaway.statement.text}
        </Takeaway>
      )}
      {!b ? (
        <Unavailable reason="data_unavailable" className="my-4" />
      ) : (
        <>
          <p className="num mt-2.5 text-[28px] leading-[1.15] font-medium tracking-[-0.03em]">{b.figure}</p>
          {b.sub && <p className="mt-0.5 text-[13px] text-muted">{b.sub}</p>}
          {b.viz ? (
            <div className={cn("mt-auto pt-3", b.bleed ? "-mx-[18px] h-[100px]" : "pb-3.5")}>{b.viz}</div>
          ) : (
            <div className="pb-4" />
          )}
        </>
      )}
    </article>
  );
}

export function ReadingCards({
  insights,
  sol,
  gainers,
  losers,
  asOf,
}: {
  insights: Section<OverviewInsights> | null | undefined;
  sol: TokenRow | null | undefined;
  gainers: TokenRow[] | null | undefined;
  losers: TokenRow[] | null | undefined;
  asOf?: string | null;
}) {
  const d = insights?.data;
  const byId = new Map((d?.cards ?? []).map((c) => [c.id, c]));
  const specs = buildCards({ insights: d, sol, gainers, losers });
  return (
    <section aria-labelledby="rc-h">
      <ReadingFilter
        heading={
          <h2 id="rc-h" className="text-[15px] font-semibold">
            Market and on-chain readings, all tracked tokens
          </h2>
        }
        asOf={asOf}
      >
        {specs.map((s) => (
          <ReadingCard key={s.id} spec={s} takeaway={byId.get(s.id)} />
        ))}
      </ReadingFilter>
    </section>
  );
}
