import Link from "next/link";
import { AnalysisChip } from "@/components/data/AnalysisChip";
import { reasonText } from "@/components/data/MetricValue";
import { Panel } from "@/components/overview/Panel";
import type { Metric } from "@/lib/api/types";
import { DASH, formatRatio, formatShare, formatVsMedian } from "@/lib/format";

type Def = {
  id: string;
  name: string;
  format: (n: number | null | undefined) => string;
};

const DEFS: Def[] = [
  { id: "volume_vs_median", name: "Volume vs median", format: formatVsMedian },
  { id: "dex_volume_to_liquidity", name: "DEX volume to liquidity", format: formatRatio },
  { id: "top_pool_share", name: "Top pool share", format: formatShare },
  { id: "buy_sell_ratio", name: "Buy to sell ratio", format: formatRatio },
];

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

export function IndicatorsPanel({ indicators }: { indicators: Record<string, Metric> }) {
  return (
    <Panel
      title="Indicators"
      caption="Analysis of public market data. Not financial advice."
      className="h-full"
    >
      <dl className="divide-y divide-line">
        {DEFS.map((d) => {
          const m = indicators[d.id];
          const missing = m?.value == null;
          return (
            <div key={d.id} className="space-y-1 py-2.5 first:pt-0 last:pb-0">
              <dt className="flex items-center justify-between gap-2 text-[13px] text-muted">
                <span className="flex items-center gap-1.5">
                  {d.name}
                  <Link
                    href={`/methodology#${d.id}`}
                    aria-label={`How ${d.name} is calculated`}
                    title="How this is calculated"
                    className="inline-flex h-4 w-4 items-center justify-center rounded-full border border-line-strong text-[10px] text-faint hover:text-fg"
                  >
                    i
                  </Link>
                </span>
                <AnalysisChip />
              </dt>
              <dd className="space-y-0.5">
                <p className="text-lg font-medium tabular-nums">
                  {missing ? <span aria-hidden="true">{DASH}</span> : d.format(m?.value)}
                </p>
                {missing && (
                  <p className="text-xs text-muted">{reasonText(m?.reason ?? "data_unavailable")}</p>
                )}
                <p className="text-xs text-faint">{sourceLabel(m)}</p>
              </dd>
            </div>
          );
        })}
      </dl>
    </Panel>
  );
}
