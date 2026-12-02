import Link from "next/link";
import { AsOfBadge } from "@/components/data/AsOfBadge";
import { TokenIcon } from "@/components/data/TokenIcon";
import { Unavailable } from "@/components/data/Unavailable";
import { formatUsd } from "@/lib/format";
import type { Section, TokenRow } from "@/lib/api/types";
import { Panel } from "./Panel";

export function UnusualVolume({ section }: { section: Section<TokenRow[]> }) {
  const rows = section.data;
  return (
    <Panel
      title="Unusual volume"
      aside={section.as_of ? <AsOfBadge asOf={section.as_of} stale={section.stale} /> : undefined}
      caption="Tokens trading well above their own recent median volume."
    >
      {rows == null ? (
        <div className="space-y-2">
          <Unavailable reason={section.reason} lastUpdated={section.as_of} />
          {section.reason === "indicators_pending" && (
            <p className="text-center text-xs text-muted">
              Tokens whose 24h volume is far above their own 7-day median will be listed here once
              volume baselines have built up.
            </p>
          )}
        </div>
      ) : rows.length === 0 ? (
        <p className="py-6 text-center text-sm text-muted">No unusual volume right now</p>
      ) : (
        <ul className="grid gap-x-8 sm:grid-cols-2 lg:grid-cols-3">
          {rows.map((t) => (
            <li key={t.mint} className="border-b border-line">
              <Link
                href={`/token/${t.mint}`}
                className="-mx-2 flex items-center gap-3 rounded-sm px-2 py-2 hover:bg-hover"
              >
                <TokenIcon src={t.image_url ?? t.market?.image_url} symbol={t.symbol} />
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium">{t.symbol}</span>
                  <span className="block truncate text-xs text-muted">{t.name}</span>
                </span>
                <span className="text-right text-[13px]">{formatUsd(t.market?.volume_24h_usd)}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}
