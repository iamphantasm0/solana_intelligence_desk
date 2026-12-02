import Link from "next/link";
import { AsOfBadge } from "@/components/data/AsOfBadge";
import { ChangePill } from "@/components/data/ChangePill";
import { TokenIcon } from "@/components/data/TokenIcon";
import { Unavailable } from "@/components/data/Unavailable";
import { formatUsd } from "@/lib/format";
import type { Section, TokenRow } from "@/lib/api/types";
import { Panel } from "./Panel";

export const SOL_MINT = "So11111111111111111111111111111111111111112";

function Stat({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="mt-0.5 text-[15px]">{children}</dd>
    </div>
  );
}

export function SolHero({ section }: { section: Section<TokenRow> }) {
  const row = section.data;
  return (
    <Panel
      title="SOL"
      aside={<AsOfBadge asOf={section.as_of} stale={section.stale} />}
      className="h-full"
    >
      {!row ? (
        <Unavailable reason={section.reason} lastUpdated={section.as_of} />
      ) : (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-3">
            <TokenIcon src={row.image_url ?? row.market?.image_url} symbol={row.symbol} size={36} eager />
            <span className="text-3xl leading-none font-semibold">
              {formatUsd(row.market?.price_usd ?? row.onchain?.price_usd)}
            </span>
            <ChangePill value={row.market?.change_24h_pct} className="text-sm" />
            <span className="text-xs text-muted">24h</span>
          </div>
          <dl className="grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-4">
            <Stat label="7d change">
              <ChangePill value={row.market?.change_7d_pct} />
            </Stat>
            <Stat label="Market cap">{formatUsd(row.market?.market_cap_usd)}</Stat>
            <Stat label="24h volume">{formatUsd(row.market?.volume_24h_usd)}</Stat>
            <Stat label="Rank">{row.market?.market_cap_rank ? `#${row.market.market_cap_rank}` : "—"}</Stat>
          </dl>
          <Link
            href={`/token/${SOL_MINT}`}
            className="inline-block text-[13px] text-accent underline-offset-2 hover:underline"
          >
            SOL detail, pools and chart →
          </Link>
        </div>
      )}
    </Panel>
  );
}
