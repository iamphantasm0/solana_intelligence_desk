import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { CoinGeckoAttribution } from "@/components/attribution/CoinGeckoAttribution";
import { AsOfBadge } from "@/components/data/AsOfBadge";
import { MetricValue } from "@/components/data/MetricValue";
import { Unavailable } from "@/components/data/Unavailable";
import { Panel } from "@/components/overview/Panel";
import { BuySellBar } from "@/components/pool/BuySellBar";
import { SeriesChart } from "@/components/token/SeriesChart";
import { apiServer } from "@/lib/api/server";
import type { PoolDetail } from "@/lib/api/types";
import { BASE58_MINT } from "@/lib/chart-range";
import { formatRelativeTime, formatUsd, shortAddress } from "@/lib/format";

export async function generateMetadata({ params }: PageProps<"/pool/[address]">): Promise<Metadata> {
  const { address } = await params;
  if (!BASE58_MINT.test(address)) return { title: "Pool not found" };
  const res = await apiServer<PoolDetail>(`/api/v1/pools/${address}`);
  if (!res.ok) return { title: "Pool research" };
  const title = `${res.data.name ?? shortAddress(address)} pool`;
  const description = `${res.data.dex ?? "DEX"} pool on Solana: price, reserve, 24h volume and trades.`;
  return { title, description, openGraph: { title, description } };
}

function Stat({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="mt-0.5 text-[15px]">{children}</dd>
    </div>
  );
}

export default async function PoolPage({ params }: PageProps<"/pool/[address]">) {
  const { address } = await params;
  if (!BASE58_MINT.test(address)) notFound();
  const res = await apiServer<PoolDetail>(`/api/v1/pools/${address}`);

  if (!res.ok) {
    const missing = res.status === 404 || res.status === 422;
    return (
      <div className="mx-auto max-w-lg space-y-3 py-16 text-center">
        {missing ? (
          <>
            <h1 className="text-3xl">Pool not found</h1>
            <p className="text-muted">We could not find a Solana pool with that address.</p>
            <Link href="/discover" className="inline-block text-accent hover:underline">
              Browse tokens →
            </Link>
          </>
        ) : (
          <Unavailable reason="data_unavailable" />
        )}
      </div>
    );
  }
  const p = res.data;

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-3xl leading-tight">{p.name ?? "Unnamed pool"}</h1>
          <p className="mt-1 text-muted">
            {p.dex ?? "Unknown DEX"} · <span className="font-mono text-xs">{shortAddress(p.address, 6, 6)}</span>
          </p>
        </div>
        <AsOfBadge asOf={p.as_of} stale={p.stale} />
      </header>

      <Panel title="Pool stats">
        <dl className="grid grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-3 lg:grid-cols-6">
          <Stat label="Base / quote">
            {p.base_symbol && p.quote_symbol ? `${p.base_symbol} / ${p.quote_symbol}` : "—"}
          </Stat>
          <Stat label="Price">
            <MetricValue value={p.price_usd} format={formatUsd} reason="data_unavailable" className="text-xl font-semibold" />
          </Stat>
          <Stat label="Reserve">
            <MetricValue value={p.reserve_usd} format={formatUsd} reason="data_unavailable" />
          </Stat>
          <Stat label="24h volume">
            <MetricValue value={p.volume_24h_usd} format={formatUsd} reason="data_unavailable" />
          </Stat>
          <Stat label="Created">{p.created_at ? formatRelativeTime(p.created_at) : "—"}</Stat>
          <Stat label="Base token">
            {p.base_mint ? (
              <Link href={`/token/${p.base_mint}`} className="text-accent hover:underline">
                View {p.base_symbol ?? "token"}
              </Link>
            ) : (
              "—"
            )}
          </Stat>
        </dl>
      </Panel>

      <div className="grid gap-4 lg:grid-cols-12">
        <div className="lg:col-span-8">
          <Panel title="Hourly price">
            <SeriesChart path={`/api/v1/pools/${address}/ohlcv`} label="Pool hourly" />
          </Panel>
        </div>
        <div className="lg:col-span-4">
          <Panel title="24h buys vs sells" className="h-full">
            <BuySellBar buys={p.buys_24h} sells={p.sells_24h} />
          </Panel>
        </div>
      </div>

      <div className="space-y-1">
        <CoinGeckoAttribution variant="inline" onchain />
        <p className="text-xs text-muted">Charts by TradingView Lightweight Charts™.</p>
      </div>
    </div>
  );
}
