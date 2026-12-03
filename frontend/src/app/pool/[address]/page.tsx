import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { CoinGeckoAttribution } from "@/components/attribution/CoinGeckoAttribution";
import { AsOfBadge } from "@/components/data/AsOfBadge";
import { MetricValue } from "@/components/data/MetricValue";
import { Unavailable } from "@/components/data/Unavailable";
import { BigFigure } from "@/components/ui/BigFigure";
import { Card } from "@/components/ui/Card";
import { PageTitle } from "@/components/ui/Headings";
import { Message } from "@/components/ui/Message";
import { BuySellBar } from "@/components/pool/BuySellBar";
import { SeriesChart } from "@/components/token/SeriesChart";
import { apiServer } from "@/lib/api/server";
import type { PoolDetail } from "@/lib/api/types";
import { BASE58_MINT } from "@/lib/chart-range";
import { DASH, formatDex, formatRelativeTime, formatUsd, shortAddress } from "@/lib/format";
import { formatUtc } from "@/lib/report-format";

export async function generateMetadata({ params }: PageProps<"/pool/[address]">): Promise<Metadata> {
  const { address } = await params;
  if (!BASE58_MINT.test(address)) return { title: "Pool not found" };
  const res = await apiServer<PoolDetail>(`/api/v1/pools/${address}`);
  if (!res.ok) return { title: "Pool research" };
  const title = `${res.data.name ?? shortAddress(address)} pool`;
  const description = `${formatDex(res.data.dex) ?? "DEX"} pool on Solana: price, reserve, 24h volume and trades.`;
  return { title, description, openGraph: { title, description } };
}

export default async function PoolPage({ params }: PageProps<"/pool/[address]">) {
  const { address } = await params;
  if (!BASE58_MINT.test(address)) notFound();
  const res = await apiServer<PoolDetail>(`/api/v1/pools/${address}`);
  if (!res.ok) {
    if (res.status === 404 || res.status === 422) {
      return <Message title="Pool not found" body="We could not find a Solana pool with that address." />;
    }
    return (
      <div className="mx-auto max-w-lg py-16">
        <Unavailable reason="data_unavailable" />
      </div>
    );
  }

  const p = res.data;
  const pair = p.base_symbol && p.quote_symbol ? `${p.base_symbol} / ${p.quote_symbol}` : DASH;
  return (
    <div>
      <PageTitle
        title={p.name ?? "Unnamed pool"}
        lede={
          <>
            {formatDex(p.dex) ?? "Unknown DEX"} pool on Solana, address{" "}
            <span title={p.address} className="num text-fg">
              {shortAddress(p.address, 6, 6)}
            </span>
          </>
        }
        aside={
          <>
            {p.base_mint && (
              <Link href={`/token/${p.base_mint}`} className="link-u text-[13px]">
                View {p.base_symbol ?? "token"}
              </Link>
            )}
            <AsOfBadge asOf={p.as_of} stale={p.stale} />
          </>
        }
      />
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <BigFigure
          label="Price"
          source="GeckoTerminal"
          value={<MetricValue value={p.price_usd} format={formatUsd} reason="data_unavailable" />}
          sub={
            <>
              Base / quote <span className="text-fg">{pair}</span>
            </>
          }
        />
        <BigFigure
          label="Liquidity"
          source="GeckoTerminal"
          value={<MetricValue value={p.reserve_usd} format={formatUsd} reason="data_unavailable" />}
          sub="Reserves in the pool, in USD"
        />
        <BigFigure
          label="24h volume"
          source="GeckoTerminal"
          value={<MetricValue value={p.volume_24h_usd} format={formatUsd} reason="data_unavailable" />}
          sub="Traded through this pool"
        />
        <BigFigure
          label="Opened"
          source="GeckoTerminal"
          value={p.created_at ? formatRelativeTime(p.created_at) : DASH}
          sub={p.created_at ? formatUtc(p.created_at) : undefined}
        />
      </div>
      <div className="mt-3 grid items-start gap-3 lg:grid-cols-[minmax(0,1fr)_320px]">
        <Card title="Hourly price and volume">
          <SeriesChart path={`/api/v1/pools/${address}/ohlcv`} label="Pool hourly" />
        </Card>
        <Card title="24h buys vs sells" source="GeckoTerminal">
          <BuySellBar buys={p.buys_24h} sells={p.sells_24h} />
        </Card>
      </div>
      <div className="mt-6 space-y-1.5">
        <CoinGeckoAttribution variant="inline" onchain />
        <p className="text-xs text-muted">Charts by TradingView Lightweight Charts™.</p>
      </div>
    </div>
  );
}
