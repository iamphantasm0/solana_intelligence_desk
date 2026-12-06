import Link from "next/link";
import { MetricValue } from "@/components/data/MetricValue";
import { Card } from "@/components/ui/Card";
import type { LiquiditySummary as Liquidity } from "@/lib/api/types";
import { formatDex, formatShare, formatUsd, formatUsdCompact } from "@/lib/format";

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex justify-between gap-2.5 border-t border-line py-[9px] text-[13px]">
      <dt className="text-muted">{label}</dt>
      <dd className="text-right">{children}</dd>
    </div>
  );
}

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
    <Card title="On-chain liquidity" source="GeckoTerminal" className="h-full">
      <p className="text-[13px] text-muted">{label}</p>
      <div className="num mt-0.5 text-[30px] leading-tight font-medium tracking-[-0.03em]">
        <MetricValue value={liquidity?.total_usd} format={formatUsdCompact} reason={missing} />
      </div>
      <dl className="mt-3.5">
        <Row label="Pools">
          <span className="num">{n > 0 ? n : <MetricValue value={null} format={formatUsd} reason={missing} />}</span>
        </Row>
        <Row label="Top pool">
          {top ? (
            <Link href={`/pool/${top.address}`} prefetch={false} className="link-u">
              {top.name ?? "Unnamed pool"}
              {top.dex ? `, ${formatDex(top.dex)}` : ""}
            </Link>
          ) : (
            <MetricValue value={null} format={formatUsd} reason={isBaseAsset ? missing : "no_pools"} />
          )}
        </Row>
        <Row label="Top pool reserves">
          <MetricValue value={top?.reserve_usd} format={formatUsdCompact} reason={isBaseAsset ? missing : "no_pools"} className="num" />
        </Row>
        <Row label="Top pool share of liquidity">
          <MetricValue
            value={liquidity?.top_pool_share}
            format={formatShare}
            reason={isBaseAsset ? missing : "no_liquidity"}
            className="num"
          />
        </Row>
      </dl>
    </Card>
  );
}
