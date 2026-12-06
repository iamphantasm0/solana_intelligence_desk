import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { CoinGeckoAttribution } from "@/components/attribution/CoinGeckoAttribution";
import { Unavailable } from "@/components/data/Unavailable";
import { Panel, PanelSkeleton } from "@/components/overview/Panel";
import { SectionBoundary } from "@/components/overview/SectionBoundary";
import { Description } from "@/components/token/Description";
import { IndicatorsPanel } from "@/components/token/IndicatorsPanel";
import { LiquidityDepth } from "@/components/token/LiquidityDepth";
import { LiquiditySummary } from "@/components/token/LiquiditySummary";
import { PoolsTable } from "@/components/token/PoolsTable";
import { PriceChart } from "@/components/token/PriceChart";
import { StatsGrid } from "@/components/token/StatsGrid";
import { TheRead } from "@/components/token/TheRead";
import { TokenHeader } from "@/components/token/TokenHeader";
import { WalletActivity } from "@/components/token/WalletActivity";
import { FetchFailure } from "@/components/ui/FetchFailure";
import { Message } from "@/components/ui/Message";
import { apiServer } from "@/lib/api/server";
import type { PoolRow, TokenDetail } from "@/lib/api/types";
import { BASE58_MINT } from "@/lib/chart-range";

const SOL_MINT = "So11111111111111111111111111111111111111112";

export async function generateMetadata({ params }: PageProps<"/token/[mint]">): Promise<Metadata> {
  const { mint } = await params;
  if (!BASE58_MINT.test(mint)) return { title: "Token not found" };
  const res = await apiServer<TokenDetail>(`/api/v1/tokens/${mint}`);
  if (!res.ok) return { title: "Token research" };
  const { symbol, name, description } = res.data.meta;
  const title = `${symbol} research`;
  const desc = description ?? `Price, on-chain liquidity and pools for ${name} (${symbol}) on Solana.`;
  return { title, description: desc, openGraph: { title, description: desc } };
}

async function PoolsSection({ mint, promise }: { mint: string; promise: ReturnType<typeof apiServer<PoolRow[]>> }) {
  const res = await promise;
  if (!res.ok) {
    return (
      <Panel title="Pools by liquidity">
        <Unavailable reason="data_unavailable" />
      </Panel>
    );
  }
  return <PoolsTable pools={res.data} isBaseAsset={mint === SOL_MINT} />;
}

export default async function TokenPage({ params }: PageProps<"/token/[mint]">) {
  const { mint } = await params;
  if (!BASE58_MINT.test(mint)) notFound();
  const poolsPromise = apiServer<PoolRow[]>(`/api/v1/tokens/${mint}/pools`);
  const res = await apiServer<TokenDetail>(`/api/v1/tokens/${mint}`);
  if (!res.ok) {
    if (res.status === 404 || res.status === 422) {
      return (
        <Message
          title="Token not found"
          body="We could not find a Solana token with that address. Check the mint and try again, or search by name."
        />
      );
    }
    return <FetchFailure status={res.status} subject="token" href={`/token/${mint}`} />;
  }

  const detail = res.data;
  const isBase = mint === SOL_MINT;
  return (
    <div>
      <TokenHeader detail={detail} />
      {/* "The read" and the rank context lines come from the backend: pass them in when the API provides them. */}
      <TheRead statements={detail.read} asOf={detail.as_of} />
      <StatsGrid
        detail={detail}
        pools={poolsPromise}
        context={{
          price: detail.context?.change_24h?.text,
          market_cap: detail.context?.market_cap?.text,
          volume: detail.context?.volume_24h?.text,
          dex_volume: detail.context?.dex_volume_24h?.text,
        }}
      />
      <PriceChart mint={mint} />
      <IndicatorsPanel indicators={detail.indicators} detail={detail} />
      <div className="mt-3 grid items-start gap-3 lg:grid-cols-[320px_minmax(0,1fr)]">
        <SectionBoundary title="On-chain liquidity">
          <LiquiditySummary liquidity={detail.liquidity} isBaseAsset={isBase} />
        </SectionBoundary>
        <SectionBoundary title="Pools by liquidity">
          <Suspense fallback={<PanelSkeleton title="Pools by liquidity" rows={4} />}>
            <PoolsSection mint={mint} promise={poolsPromise} />
          </Suspense>
        </SectionBoundary>
      </div>
      <div className="mt-3">
        <SectionBoundary title="How deep is this market?">
          <Suspense fallback={<PanelSkeleton title="How deep is this market?" rows={4} />}>
            <LiquidityDepth mint={mint} />
          </Suspense>
        </SectionBoundary>
      </div>
      <div className="mt-3">
        <SectionBoundary title="Who is trading this?">
          <Suspense fallback={<PanelSkeleton title="Who is trading this?" rows={4} />}>
            <WalletActivity mint={mint} />
          </Suspense>
        </SectionBoundary>
      </div>
      <div className="mt-3">
        <Description text={detail.meta.description} />
      </div>
      <div className="mt-6 space-y-1.5">
        <CoinGeckoAttribution variant="inline" onchain />
        <p className="text-xs text-muted">Charts by TradingView Lightweight Charts™.</p>
      </div>
    </div>
  );
}
