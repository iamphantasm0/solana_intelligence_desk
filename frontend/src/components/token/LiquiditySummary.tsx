import Link from "next/link";
import { MetricValue } from "@/components/data/MetricValue";
import { Panel } from "@/components/overview/Panel";
import { CoinGeckoAttribution } from "@/components/attribution/CoinGeckoAttribution";
import type { LiquiditySummary as Liquidity } from "@/lib/api/types";
import { formatShare, formatUsd } from "@/lib/format";

/**
 * Renders `detail.liquidity`: the same pool set that feeds the top_pool_share indicator,
 * so the panel and the indicator always agree. `liquidity` is null for base assets (SOL).
 */
export function LiquiditySummary({
  liquidity,
  isBaseAsset = false,
}: {
  liquidity: Liquidity | null | undefined;
  isBaseAsset?: boolean;
}) {
  const top = liquidity?.top_pool ?? null;
  const n = liquidity?.pool_count ?? 0;
  const label = n > 0 ? `Total liquidity (top ${n} ${n === 1 ? "pool" : "pools"})` : "Total liquidity (top pools)";
  const missing = isBaseAsset ? "not_meaningful_for_base_asset" : "data_unavailable";
  return (
    <Panel title="On-chain liquidity" className="h-full">
      <dl className="space-y-3">
        <div>
          <dt className="text-xs text-muted">{label}</dt>
          <dd className="text-xl font-semibold">
            <MetricValue value={liquidity?.total_usd} format={formatUsd} reason={missing} />
          </dd>
        </div>
        <div>
          <dt className="text-xs text-muted">Top pool</dt>
          <dd>
            {top ? (
              <Link href={`/pool/${top.address}`} className="text-accent hover:underline">
                {top.name ?? "Unnamed pool"}
                <span className="text-muted"> · {top.dex ?? "unknown dex"}</span>
              </Link>
            ) : (
              <MetricValue value={null} format={formatUsd} reason={isBaseAsset ? missing : "no_pools"} />
            )}
          </dd>
        </div>
        <div>
          <dt className="text-xs text-muted">Top pool share of liquidity</dt>
          <dd>
            <MetricValue value={liquidity?.top_pool_share} format={formatShare} reason={isBaseAsset ? missing : "no_liquidity"} />
          </dd>
        </div>
      </dl>
      <CoinGeckoAttribution variant="inline" onchain className="mt-4" />
    </Panel>
  );
}
