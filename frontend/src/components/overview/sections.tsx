import { Unavailable } from "@/components/data/Unavailable";
import type { ApiResult } from "@/lib/api/server";
import type { Overview } from "@/lib/api/types";
import { SolHero } from "./SolHero";
import { EcosystemStats } from "./EcosystemStats";
import { MoversList } from "./MoversList";
import { TrendingPools } from "./TrendingPools";
import { UnusualVolume } from "./UnusualVolume";
import { Panel } from "./Panel";

export type OverviewPromise = Promise<ApiResult<Overview>>;

function Failed({ title, className }: { title: string; className?: string }) {
  return (
    <Panel title={title} className={className}>
      <Unavailable reason="data_unavailable" />
    </Panel>
  );
}

/** Async server sections: each awaits the shared (deduped) overview request on its own. */
export async function SolHeroSection({ overview }: { overview: OverviewPromise }) {
  const r = await overview;
  return r.ok ? <SolHero section={r.data.sol} /> : <Failed title="SOL" className="h-full" />;
}

export async function EcosystemSection({ overview }: { overview: OverviewPromise }) {
  const r = await overview;
  return r.ok ? <EcosystemStats section={r.data.ecosystem} /> : <Failed title="Ecosystem" className="h-full" />;
}

export async function MoversSection({ overview, kind }: { overview: OverviewPromise; kind: "gainers" | "losers" }) {
  const r = await overview;
  return r.ok ? (
    <MoversList kind={kind} section={r.data[kind]} />
  ) : (
    <Failed title={kind === "gainers" ? "Top gainers" : "Top losers"} className="h-full" />
  );
}

export async function PoolsSection({ overview }: { overview: OverviewPromise }) {
  const r = await overview;
  return r.ok ? <TrendingPools section={r.data.trending_pools} /> : <Failed title="Trending pools" className="h-full" />;
}

export async function UnusualVolumeSection({ overview }: { overview: OverviewPromise }) {
  const r = await overview;
  return r.ok ? <UnusualVolume section={r.data.unusual_volume} /> : <Failed title="Unusual volume" />;
}
