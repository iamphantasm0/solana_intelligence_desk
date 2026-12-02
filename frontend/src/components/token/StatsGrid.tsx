import { ChangePill } from "@/components/data/ChangePill";
import { MetricValue } from "@/components/data/MetricValue";
import { Panel } from "@/components/overview/Panel";
import type { TokenDetail } from "@/lib/api/types";
import { formatUsd } from "@/lib/format";

const BASE_ASSET = "So11111111111111111111111111111111111111112";

function Stat({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="mt-0.5 text-[15px]">{children}</dd>
    </div>
  );
}

export function StatsGrid({ detail }: { detail: TokenDetail }) {
  const { market, onchain, meta } = detail;
  const noMarket = meta.coingecko_id ? "data_unavailable" : "not_listed_on_coingecko";
  const onchainReason = meta.mint === BASE_ASSET ? "not_meaningful_for_base_asset" : "data_unavailable";
  return (
    <Panel title="Market stats">
      <dl className="grid grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-3 lg:grid-cols-4">
        <Stat label="Price">
          <MetricValue
            value={market?.price_usd ?? onchain?.price_usd}
            format={formatUsd}
            reason={noMarket}
            className="text-xl font-semibold"
          />
        </Stat>
        <Stat label="24h change">
          <ChangePill value={market?.change_24h_pct} />
        </Stat>
        <Stat label="7d change">
          <ChangePill value={market?.change_7d_pct} />
        </Stat>
        <Stat label="Market cap">
          <MetricValue value={market?.market_cap_usd} format={formatUsd} reason={noMarket} />
        </Stat>
        <Stat label="24h volume (CoinGecko, all venues)">
          <MetricValue value={market?.volume_24h_usd} format={formatUsd} reason={noMarket} />
        </Stat>
        <Stat label="24h volume (on-chain, top pools)">
          <MetricValue value={onchain?.volume_24h_usd} format={formatUsd} reason={onchainReason} />
        </Stat>
        <Stat label="On-chain liquidity">
          <MetricValue value={onchain?.liquidity_usd} format={formatUsd} reason={onchainReason} />
        </Stat>
      </dl>
    </Panel>
  );
}
