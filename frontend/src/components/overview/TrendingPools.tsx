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
    >
      {rows == null ? (
        <Unavailable reason={section.reason} lastUpdated={section.as_of} />
      ) : rows.length === 0 ? (
        <p className="py-6 text-center text-sm text-muted">No trending pools right now</p>
      ) : (
        <ul className="-my-1.5 divide-y divide-line">
          {rows.map((p) => (
            <li key={p.address}>
              <Link
                href={`/pool/${p.address}`}
                className="-mx-2 flex items-center gap-3 rounded-sm px-2 py-2 hover:bg-hover"
              >
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium">{p.name ?? "Unnamed pool"}</span>
                  <span className="block truncate text-xs text-muted">{p.dex ?? "unknown dex"}</span>
                </span>
                <span className="text-right text-xs text-muted">
                  <span className="block text-[13px] text-fg">{formatUsd(p.reserve_usd)}</span>
                  <span className="block">reserve</span>
                </span>
                <span className="text-right text-xs text-muted">
                  <span className="block text-[13px] text-fg">{formatUsd(p.volume_24h_usd)}</span>
                  <span className="block">24h vol</span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
      <CoinGeckoAttribution variant="inline" onchain className="mt-3" />
    </Panel>
  );
}
