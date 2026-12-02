import Link from "next/link";
import { MetricValue } from "@/components/data/MetricValue";
import { Panel } from "@/components/overview/Panel";
import { CoinGeckoAttribution } from "@/components/attribution/CoinGeckoAttribution";
import type { OnchainStats, PoolRow } from "@/lib/api/types";
import { formatPct, formatUsd } from "@/lib/format";

/** `pools` (sorted by reserve) is the fallback when the token payload carries no top pool. */
export function LiquiditySummary({
  onchain,
  pools,
}: {
  onchain: OnchainStats | null | undefined;
  pools?: PoolRow[] | null;
}) {
  const top = onchain?.top_pool ?? pools?.[0] ?? null;
  const raw =
    top?.reserve_usd != null && onchain?.liquidity_usd ? (top.reserve_usd / onchain.liquidity_usd) * 100 : null;
  // Upstream liquidity and pool reserve come from different snapshots; a share over 100% is noise.
  const share = raw != null && raw <= 100 ? raw : null;
  return (
    <Panel title="On-chain liquidity" className="h-full">
      <dl className="space-y-3">
        <div>
          <dt className="text-xs text-muted">Total liquidity (top pools)</dt>
          <dd className="text-xl font-semibold">
            <MetricValue value={onchain?.liquidity_usd} format={formatUsd} reason="data_unavailable" />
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
              <MetricValue value={null} format={formatUsd} reason="no_pools" />
            )}
          </dd>
        </div>
        <div>
          <dt className="text-xs text-muted">Top pool share of liquidity</dt>
          <dd>
            <MetricValue value={share} format={(n) => formatPct(n, { digits: 1 })} reason="no_liquidity" />
          </dd>
        </div>
      </dl>
      <CoinGeckoAttribution variant="inline" onchain className="mt-4" />
    </Panel>
  );
}
