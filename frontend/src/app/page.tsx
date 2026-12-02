import type { Metadata } from "next";
import { Suspense } from "react";
import { CoinGeckoAttribution } from "@/components/attribution/CoinGeckoAttribution";
import { apiServer } from "@/lib/api/server";
import type { Overview } from "@/lib/api/types";
import { PanelSkeleton } from "@/components/overview/Panel";
import { SectionBoundary } from "@/components/overview/SectionBoundary";
import {
  EcosystemSection,
  MoversSection,
  PoolsSection,
  SolHeroSection,
  UnusualVolumeSection,
} from "@/components/overview/sections";

export const metadata: Metadata = { title: "Solana ecosystem overview" };

function Slot({
  title,
  rows,
  className,
  children,
}: {
  title: string;
  rows?: number;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <div className={className}>
      <SectionBoundary title={title}>
        <Suspense fallback={<PanelSkeleton title={title} rows={rows} className="h-full" />}>{children}</Suspense>
      </SectionBoundary>
    </div>
  );
}

export default function Home() {
  // One request; each section awaits the same promise inside its own Suspense boundary.
  const overview = apiServer<Overview>("/api/v1/overview");
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-1">
        <div>
          <h1 className="text-3xl leading-tight">Solana ecosystem overview</h1>
          <p className="text-muted">SOL, market breadth, movers and on-chain activity in one view.</p>
        </div>
        <CoinGeckoAttribution variant="inline" />
      </div>
      <div className="grid gap-4 lg:grid-cols-12">
        <Slot title="SOL" rows={3} className="lg:col-span-5">
          <SolHeroSection overview={overview} />
        </Slot>
        <Slot title="Ecosystem" rows={3} className="lg:col-span-7">
          <EcosystemSection overview={overview} />
        </Slot>
        <Slot title="Top gainers" className="lg:col-span-4">
          <MoversSection overview={overview} kind="gainers" />
        </Slot>
        <Slot title="Top losers" className="lg:col-span-4">
          <MoversSection overview={overview} kind="losers" />
        </Slot>
        <Slot title="Trending pools" className="lg:col-span-4">
          <PoolsSection overview={overview} />
        </Slot>
        <Slot title="Unusual volume" rows={2} className="lg:col-span-12">
          <UnusualVolumeSection overview={overview} />
        </Slot>
      </div>
      <CoinGeckoAttribution variant="inline" onchain />
    </div>
  );
}
