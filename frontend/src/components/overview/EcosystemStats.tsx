import { AsOfBadge } from "@/components/data/AsOfBadge";
import { ChangePill } from "@/components/data/ChangePill";
import { Unavailable } from "@/components/data/Unavailable";
import { formatNumber, formatUsd } from "@/lib/format";
import type { components } from "@/lib/api/schema";
import type { Section } from "@/lib/api/types";
import { Panel } from "./Panel";

type Stats = components["schemas"]["EcosystemStats"];

function Stat({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="mt-0.5 text-[15px]">{children}</dd>
    </div>
  );
}

function Breadth({ advancers, decliners, total }: { advancers: number; decliners: number; total: number }) {
  const flat = Math.max(0, total - advancers - decliners);
  const denom = Math.max(1, advancers + decliners + flat);
  return (
    <div>
      <div
        role="img"
        aria-label={`${advancers} advancers, ${decliners} decliners, ${flat} unchanged`}
        className="flex h-2 w-full overflow-hidden rounded-full bg-hover"
      >
        <div className="bg-pos" style={{ width: `${(advancers / denom) * 100}%` }} />
        <div className="bg-line-strong" style={{ width: `${(flat / denom) * 100}%` }} />
        <div className="bg-neg" style={{ width: `${(decliners / denom) * 100}%` }} />
      </div>
      <div className="mt-1.5 flex justify-between text-xs">
        <span className="text-pos">▲ {formatNumber(advancers, { maximumFractionDigits: 0 })} advancers</span>
        <span className="text-neg">{formatNumber(decliners, { maximumFractionDigits: 0 })} decliners ▼</span>
      </div>
    </div>
  );
}

export function EcosystemStats({ section }: { section: Section<Stats> }) {
  const d = section.data;
  return (
    <Panel
      title="Ecosystem"
      aside={<AsOfBadge asOf={section.as_of} stale={section.stale} />}
      caption="Across the tokens tracked by this desk."
      className="h-full"
    >
      {!d ? (
        <Unavailable reason={section.reason} lastUpdated={section.as_of} />
      ) : (
        <div className="space-y-4">
          <dl className="grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-4">
            <Stat label="Tracked tokens">{formatNumber(d.tracked_tokens, { maximumFractionDigits: 0 })}</Stat>
            <Stat label="Total market cap">{formatUsd(d.total_market_cap_usd)}</Stat>
            <Stat label="Total 24h volume">{formatUsd(d.total_volume_24h_usd)}</Stat>
            <Stat label="Median 24h change">
              <ChangePill value={d.median_change_24h_pct} />
            </Stat>
          </dl>
          <Breadth advancers={d.advancers} decliners={d.decliners} total={d.tracked_tokens} />
        </div>
      )}
    </Panel>
  );
}
