import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { CoinGeckoAttribution } from "@/components/attribution/CoinGeckoAttribution";
import { Unavailable } from "@/components/data/Unavailable";
import { Panel, PanelSkeleton } from "@/components/overview/Panel";
import { SectionBoundary } from "@/components/overview/SectionBoundary";
import { Description } from "@/components/token/Description";
import { ExternalLinks } from "@/components/token/ExternalLinks";
import { IndicatorsPanel } from "@/components/token/IndicatorsPanel";
import { LiquiditySummary } from "@/components/token/LiquiditySummary";
import { PoolsTable } from "@/components/token/PoolsTable";
import { PriceChart } from "@/components/token/PriceChart";
import { StatsGrid } from "@/components/token/StatsGrid";
import { TokenHeader } from "@/components/token/TokenHeader";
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
      <Panel title="Pools">
        <Unavailable reason="data_unavailable" />
      </Panel>
    );
  }
  return <PoolsTable pools={res.data} isBaseAsset={mint === SOL_MINT} />;
}

async function LiquiditySection({
  detail,
  promise,
}: {
  detail: TokenDetail;
  promise: ReturnType<typeof apiServer<PoolRow[]>>;
}) {
  const res = await promise;
  const pools = res.ok && detail.meta.mint !== SOL_MINT ? res.data : null;
  return <LiquiditySummary onchain={detail.onchain} pools={pools} />;
}

function Message({ title, body }: { title: string; body: string }) {
  return (
    <div className="mx-auto max-w-lg space-y-3 py-16 text-center">
      <h1 className="text-3xl">{title}</h1>
      <p className="text-muted">{body}</p>
      <Link href="/discover" className="inline-block text-accent hover:underline">
        Browse tokens →
      </Link>
    </div>
  );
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
    return (
      <div className="mx-auto max-w-lg space-y-3 py-12">
        <Unavailable reason="data_unavailable" />
      </div>
    );
  }
  const detail = res.data;

  return (
    <div className="space-y-5">
      <TokenHeader detail={detail} />
      <StatsGrid detail={detail} />
      <div className="grid gap-4 lg:grid-cols-12">
        <div className="lg:col-span-8">
          <PriceChart mint={mint} />
        </div>
        <div className="grid gap-4 lg:col-span-4">
          <SectionBoundary title="On-chain liquidity">
            <Suspense fallback={<PanelSkeleton title="On-chain liquidity" rows={3} />}>
              <LiquiditySection detail={detail} promise={poolsPromise} />
            </Suspense>
          </SectionBoundary>
          <IndicatorsPanel indicators={detail.indicators} />
        </div>
      </div>
      <SectionBoundary title="Pools">
        <Suspense fallback={<PanelSkeleton title="Pools" rows={4} />}>
          <PoolsSection mint={mint} promise={poolsPromise} />
        </Suspense>
      </SectionBoundary>
      <Description text={detail.meta.description} />
      <ExternalLinks links={detail.links} />
      <div className="space-y-1">
        <CoinGeckoAttribution variant="inline" onchain />
        <p className="text-xs text-muted">Charts by TradingView Lightweight Charts™.</p>
      </div>
    </div>
  );
}
