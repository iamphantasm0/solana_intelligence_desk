import { Suspense, type ReactNode } from "react";
import { ChangePill } from "@/components/data/ChangePill";
import { MetricValue } from "@/components/data/MetricValue";
import { BigFigure } from "@/components/ui/BigFigure";
import { MiniBars } from "@/components/ui/viz";
import type { ApiResult } from "@/lib/api/server";
import type { PoolRow, TokenDetail } from "@/lib/api/types";
import { formatShare, formatUsd } from "@/lib/format";
import { TokenSparkline } from "./TokenSparkline";

const BASE_ASSET = "So11111111111111111111111111111111111111112";

/** Rank or comparison lines under each figure. Supplied by the backend; absent until it is. */
export type FigureContext = Partial<Record<"price" | "market_cap" | "volume" | "dex_volume", ReactNode>>;

async function PoolVolumeBars({ promise }: { promise: Promise<ApiResult<PoolRow[]>> }) {
  const res = await promise;
  if (!res.ok) return null;
  const vols = res.data
    .map((p) => p.volume_24h_usd ?? 0)
    .filter((v) => v > 0)
    .sort((a, b) => b - a)
    .slice(0, 14);
  if (vols.length === 0) return null;
  return (
    <MiniBars
      values={vols}
      tone="series"
      label={`24h volume of the ${vols.length} busiest pools, largest first`}
    />
  );
}

/** Four big-figure cards: price, market cap, all-market volume and Solana DEX volume. */
export function StatsGrid({
  detail,
  pools,
  context,
}: {
  detail: TokenDetail;
  pools?: Promise<ApiResult<PoolRow[]>>;
  context?: FigureContext;
}) {
  const { market, onchain, meta, indicators, liquidity } = detail;
  const mint = meta.mint;
  const noMarket = meta.coingecko_id ? "data_unavailable" : "not_listed_on_coingecko";
  const onchainReason = mint === BASE_ASSET ? "not_meaningful_for_base_asset" : "data_unavailable";
  const vm = indicators?.volume_vs_median;
  const vol = market?.volume_24h_usd;
  const median =
    vm?.source === "coingecko_aggregate" && vm.value != null && vol != null && vm.value > -1 ? vol / (1 + vm.value) : null;
  const dexShare =
    onchain?.volume_24h_usd != null && vol ? onchain.volume_24h_usd / vol : null;
  const poolCount = liquidity?.pool_count;
  const priceTone = market?.change_7d_pct != null ? (market.change_7d_pct < 0 ? "down" : "up") : "auto";

  return (
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <BigFigure
        label="Price"
        source={market ? "CoinGecko" : "GeckoTerminal"}
        value={<MetricValue value={market?.price_usd ?? onchain?.price_usd} format={formatUsd} reason={noMarket} />}
        sub={
          market ? (
            <>
              <ChangePill value={market.change_24h_pct} digits={1} /> 24h, <ChangePill value={market.change_7d_pct} digits={1} /> 7d
            </>
          ) : (
            "On-chain price, top DEX pool"
          )
        }
        context={context?.price}
        viz={<TokenSparkline mint={mint} field="prices" tone={priceTone} />}
      />
      <BigFigure
        label="Market cap"
        source="CoinGecko"
        value={<MetricValue value={market?.market_cap_usd} format={formatUsd} reason={noMarket} />}
        sub={market?.market_cap_rank ? `Rank #${market.market_cap_rank} on CoinGecko` : undefined}
        context={context?.market_cap}
        viz={market ? <TokenSparkline mint={mint} field="market_caps" tone={priceTone} /> : undefined}
      />
      <BigFigure
        label="24h volume, all markets"
        source="CoinGecko"
        value={<MetricValue value={vol} format={formatUsd} reason={noMarket} />}
        sub={
          median != null && vm?.value != null ? (
            <>
              <span className="num">{(1 + vm.value).toFixed(1)}×</span> its {formatUsd(median)} median day
            </>
          ) : undefined
        }
        context={context?.volume}
        viz={market ? <TokenSparkline mint={mint} field="volumes" tone="series" /> : undefined}
      />
      <BigFigure
        label="24h DEX volume, Solana"
        source="GeckoTerminal"
        value={<MetricValue value={onchain?.volume_24h_usd} format={formatUsd} reason={onchainReason} />}
        sub={
          dexShare != null || poolCount ? (
            <>
              {dexShare != null && `${formatShare(dexShare)} of all-market volume`}
              {dexShare != null && poolCount ? ", " : ""}
              {poolCount ? `${poolCount} ${poolCount === 1 ? "pool" : "pools"}` : ""}
            </>
          ) : undefined
        }
        context={context?.dex_volume}
        vizMode="inset"
        viz={
          pools && mint !== BASE_ASSET ? (
            <Suspense fallback={null}>
              <PoolVolumeBars promise={pools} />
            </Suspense>
          ) : undefined
        }
      />
    </div>
  );
}
