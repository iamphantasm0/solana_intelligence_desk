import Link from "next/link";
import { AsOfBadge } from "@/components/data/AsOfBadge";
import { Unavailable } from "@/components/data/Unavailable";
import { CoinGeckoAttribution } from "@/components/attribution/CoinGeckoAttribution";
import { formatUsd } from "@/lib/format";
import type { PoolRow, Section } from "@/lib/api/types";
import { Panel } from "./Panel";

export function TrendingPools({ section }: { section: Section<PoolRow[]> }) {
  const rows = section.data;
  return (
    <Panel
      title="Trending pools"
      aside={<AsOfBadge asOf={section.as_of} stale={section.stale} />}
      className="h-full"
      footer={<CoinGeckoAttribution variant="inline" onchain />}
    >
      {rows == null ? (
        <Unavailable reason={section.reason} lastUpdated={section.as_of} />
      ) : rows.length === 0 ? (
        <p className="py-6 text-center text-sm text-muted">No trending pools right now</p>
      ) : (
        <ul className="-mx-2 divide-y divide-line-soft">
          {rows.map((p) => (
            <li key={p.address}>
              <Link href={`/pool/${p.address}`} className="flex items-center gap-3 rounded-lg px-2 py-2 hover:bg-raised">
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-semibold">{p.name ?? "Unnamed pool"}</span>
                  <span className="block truncate text-[12.5px] text-muted">{p.dex ?? "unknown dex"}</span>
                </span>
                <span className="text-right text-xs text-muted">
                  <span className="num block text-[13.5px] text-fg">{formatUsd(p.reserve_usd)}</span>
                  <span className="block">liquidity</span>
                </span>
                <span className="text-right text-xs text-muted">
                  <span className="num block text-[13.5px] text-fg">{formatUsd(p.volume_24h_usd)}</span>
                  <span className="block">24h vol</span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}
