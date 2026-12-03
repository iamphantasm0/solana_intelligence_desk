import Link from "next/link";
import type { ReactNode } from "react";
import { AnalysisChip } from "@/components/data/AnalysisChip";
import { reasonText } from "@/components/data/MetricValue";
import { cardClass } from "@/components/ui/Card";
import { SectionHeader } from "@/components/ui/Headings";
import { SegBar, SegLegend } from "@/components/ui/viz";
import type { Metric, TokenDetail } from "@/lib/api/types";
import { DASH, formatDex, formatRatio, formatShare, formatUsdCompact, formatVsMedian } from "@/lib/format";
import { cn } from "@/lib/cn";
import { VolumeDays } from "./VolumeDays";

/** Where a metric's inputs come from, so values are never compared across sources. */
export function sourceLabel(metric: Metric | undefined): string {
  switch (metric?.source) {
    case "coingecko_aggregate":
      return "CoinGecko aggregate volume, all markets";
    case "onchain_top_pool":
      return "On-chain volume, top DEX pool";
    default:
      return "On-chain, all pools";
  }
}

const shortSource = (m: Metric | undefined) => (m?.source === "coingecko_aggregate" ? "CoinGecko" : "GeckoTerminal");

type Reading = { value: ReactNode; text: ReactNode; viz?: ReactNode };
type Def = { id: string; name: string; read: (v: number, m: Metric, d: Partial<TokenDetail>) => Reading };

const DEFS: Def[] = [
  {
    id: "volume_vs_median",
    name: "Volume vs median",
    read: (v, m, d) => {
      const vol = m.source === "onchain_top_pool" ? d.onchain?.top_pool?.volume_24h_usd : d.market?.volume_24h_usd;
      const median = vol != null && v > -1 ? vol / (1 + v) : null;
      return {
        value: `${(1 + v).toFixed(1)}×`,
        text: (
          <>
            <span>{formatVsMedian(v)}</span>
            {median != null && `: ${formatUsdCompact(vol)} in the last 24h against a ${formatUsdCompact(median)} median day.`}
          </>
        ),
        viz:
          median != null && vol != null && d.meta?.mint ? (
            <VolumeDays mint={d.meta.mint} now={vol} median={median} />
          ) : undefined,
      };
    },
  },
  {
    id: "dex_volume_to_liquidity",
    name: "DEX volume to liquidity",
    read: (v, _m, d) => {
      const vol = d.onchain?.volume_24h_usd;
      const liq = d.liquidity?.total_usd ?? d.onchain?.liquidity_usd;
      return {
        value: (
          <>
            <span>{formatRatio(v)}</span>
            <span aria-hidden="true">×</span>
          </>
        ),
        text: "On-chain volume over 24 hours, as a multiple of the liquidity in the token's pools.",
        viz:
          vol != null && liq != null ? (
            <>
              <SegBar
                label={`Volume ${formatUsdCompact(vol)} against liquidity ${formatUsdCompact(liq)}`}
                parts={[
                  { value: vol, tone: "series", label: "Volume" },
                  { value: liq, tone: "dim", label: "Liquidity" },
                ]}
              />
              <SegLegend
                left={
                  <>
                    Volume <b>{formatUsdCompact(vol)}</b>
                  </>
                }
                right={
                  <>
                    Liquidity <b>{formatUsdCompact(liq)}</b>
                  </>
                }
              />
            </>
          ) : undefined,
      };
    },
  },
  {
    id: "top_pool_share",
    name: "Top pool share",
    read: (v, _m, d) => {
      const top = d.liquidity?.top_pool;
      const others = Math.max(0, (d.liquidity?.pool_count ?? 1) - 1);
      // The backend's figure, so this card and "The read" quote one number: the top pool's 24h
      // volume over the token's DEX volume across all pools. The fallback is the same formula.
      const volShare =
        d.context?.top_pool_volume_share ??
        (top?.volume_24h_usd != null && d.onchain?.volume_24h_usd ? Math.min(1, top.volume_24h_usd / d.onchain.volume_24h_usd) : null);
      const otherLabel = `other ${others} ${others === 1 ? "pool" : "pools"}`;
      return {
        value: formatShare(v),
        text: top ? (
          <>
            {top.name ?? "The top pool"}
            {top.dex ? ` on ${formatDex(top.dex)}` : ""} holds the largest slice of liquidity
            {volShare != null ? ` and ${formatShare(volShare)} of DEX volume.` : "."}
          </>
        ) : (
          "Share of liquidity held by the largest pool."
        ),
        viz: (
          <div className="space-y-2.5">
            <div>
              <SegBar
                label={`Top pool holds ${formatShare(v)} of liquidity`}
                parts={[
                  { value: v, tone: "series", label: "Top pool liquidity" },
                  { value: 1 - v, tone: "dim", label: "Other pools" },
                ]}
              />
              <SegLegend
                left={
                  <>
                    Liquidity <b>{formatShare(v)}</b>
                  </>
                }
                right={otherLabel}
              />
            </div>
            {volShare != null && (
              <div>
                <SegBar
                  label={`Top pool handled ${formatShare(volShare)} of DEX volume`}
                  parts={[
                    { value: volShare, tone: "series", label: "Top pool volume" },
                    { value: 1 - volShare, tone: "dim", label: "Other pools" },
                  ]}
                />
                <SegLegend
                  left={
                    <>
                      Volume <b>{formatShare(volShare)}</b>
                    </>
                  }
                  right={otherLabel}
                />
              </div>
            )}
          </div>
        ),
      };
    },
  },
  {
    id: "buy_sell_ratio",
    name: "Buy to sell ratio",
    read: (v) => {
      const buys = v / (1 + v);
      return {
        value: formatRatio(v),
        text: "Buy transactions per sell across the token's pools in 24 hours.",
        viz: (
          <>
            <SegBar
              label={`${formatShare(buys)} buys and ${formatShare(1 - buys)} sells`}
              parts={[
                { value: buys, tone: "up", label: "Buys" },
                { value: 1 - buys, tone: "down", label: "Sells" },
              ]}
            />
            <SegLegend
              left={
                <>
                  <b>{formatShare(buys)}</b> buys
                </>
              }
              right={
                <>
                  <b>{formatShare(1 - buys)}</b> sells
                </>
              }
            />
          </>
        ),
      };
    },
  },
];

/**
 * The token's four computed readings as Analysis cards, each with a small visual and a link
 * to its definition. `detail` supplies the figures the visuals compare against.
 */
export function IndicatorsPanel({
  indicators,
  detail = {},
}: {
  indicators: Record<string, Metric>;
  detail?: Partial<TokenDetail>;
}) {
  return (
    <section aria-labelledby="analysis-h">
      <SectionHeader id="analysis-h" title="Analysis" note="Four readings of trading activity, computed from the figures above. Not financial advice." />
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {DEFS.map((d) => {
          const m = indicators[d.id];
          const v = m?.value;
          const r = v != null && Number.isFinite(v) ? d.read(v, m, detail) : null;
          const hid = `ind-${d.id}`;
          return (
            <article key={d.id} aria-labelledby={hid} className={cn(cardClass, "flex flex-col gap-1.5 px-[18px] pt-4 pb-[18px]")}>
              <div className="flex items-center justify-between gap-2">
                <AnalysisChip />
                <span className="text-xs text-muted">{shortSource(m)}</span>
              </div>
              <h3 className="mt-1.5 flex items-center gap-1.5 text-[13.5px] font-medium text-muted">
                <span id={hid}>{d.name}</span>
                <Link
                  href={`/methodology#${d.id}`}
                  aria-label={`How ${d.name} is calculated`}
                  title="How this is calculated"
                  className="inline-flex size-4 items-center justify-center rounded-full border border-line text-[10px] text-muted hover:border-accent hover:text-fg"
                >
                  i
                </Link>
              </h3>
              <div className="num text-[28px] leading-[1.1] font-medium tracking-[-0.03em]">
                {r ? r.value : <span aria-hidden="true">{DASH}</span>}
              </div>
              <p className="text-[13.5px] leading-[1.45]">{r ? r.text : reasonText(m?.reason ?? "data_unavailable")}</p>
              {r?.viz && <div className="mt-auto pt-3">{r.viz}</div>}
              <p className={cn("text-xs text-muted", r?.viz ? "pt-2" : "mt-auto pt-3")}>{sourceLabel(m)}</p>
            </article>
          );
        })}
      </div>
    </section>
  );
}
