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
import { BandHeader } from "@/components/ui/Headings";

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

/*
 * The overview is a stack of bands: the lede, then "At a glance" tiles, then question-led
 * sections. New insight sections slot in as further <section> bands in reading order.
 */
export default function Home() {
  // One request; each section awaits the same promise inside its own Suspense boundary.
  const overview = apiServer<Overview>("/api/v1/overview");
  return (
    <div>
      <section aria-labelledby="headline" className="mt-8 mb-10 max-w-[1010px] sm:mt-[52px]">
        <h1
          id="headline"
          className="font-serif text-[34px] leading-[1.08] tracking-[-0.01em] text-balance sm:text-[42px] lg:text-[54px]"
        >
          Solana ecosystem overview
        </h1>
        <p className="mt-3.5 max-w-[72ch] text-base text-muted">
          SOL, market breadth, unusual volume, movers and trending pools across the Solana tokens this desk tracks.
        </p>
        <div aria-hidden="true" className="mt-6 mb-3 h-px w-[132px]" style={{ background: "var(--grad)" }} />
        <CoinGeckoAttribution variant="inline" onchain />
      </section>

      <section aria-labelledby="glance-h">
        <BandHeader id="glance-h" title="At a glance" />
        <div className="grid gap-3 lg:grid-cols-3">
          <Slot title="SOL" rows={3}>
            <SolHeroSection overview={overview} />
          </Slot>
          <Slot title="Ecosystem" rows={3} className="lg:col-span-2">
            <EcosystemSection overview={overview} />
          </Slot>
        </div>
      </section>

      <div className="mt-[68px]">
        <Slot title="Unusual volume" rows={2}>
          <UnusualVolumeSection overview={overview} />
        </Slot>
      </div>

      <section aria-labelledby="movers-h" className="mt-[68px]">
        <BandHeader id="movers-h" title="Movers and trending pools" />
        <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
          <Slot title="Top gainers">
            <MoversSection overview={overview} kind="gainers" />
          </Slot>
          <Slot title="Top losers">
            <MoversSection overview={overview} kind="losers" />
          </Slot>
          <Slot title="Trending pools" className="md:col-span-2 lg:col-span-1">
            <PoolsSection overview={overview} />
          </Slot>
        </div>
      </section>
    </div>
  );
}
