import { AsOfBadge } from "@/components/data/AsOfBadge";
import { ChangePill } from "@/components/data/ChangePill";
import { Unavailable } from "@/components/data/Unavailable";
import { BigFigure } from "@/components/ui/BigFigure";
import { Card } from "@/components/ui/Card";
import { SegBar, SegLegend } from "@/components/ui/viz";
import { formatNumber, formatUsd } from "@/lib/format";
import type { components } from "@/lib/api/schema";
import type { Section } from "@/lib/api/types";

type Stats = components["schemas"]["EcosystemStats"];

const n0 = (n: number) => formatNumber(n, { maximumFractionDigits: 0 });

/** Two tiles: market breadth across tracked tokens, and their combined size. */
export function EcosystemStats({ section }: { section: Section<Stats> }) {
  const d = section.data;
  if (!d) {
    return (
      <Card title="Ecosystem" className="h-full">
        <Unavailable reason={section.reason} lastUpdated={section.as_of} />
      </Card>
    );
  }
  const flat = Math.max(0, d.tracked_tokens - d.advancers - d.decliners);
  const asOf = <AsOfBadge asOf={section.as_of} stale={section.stale} />;
  return (
    <div className="grid h-full gap-3 sm:grid-cols-2">
      <BigFigure
        label="Market breadth"
        source={asOf}
        value={
          <>
            {n0(d.advancers)} <span className="font-sans text-[15px] tracking-normal text-muted">up</span>
            <span className="px-2 text-muted">/</span>
            {n0(d.decliners)} <span className="font-sans text-[15px] tracking-normal text-muted">down</span>
          </>
        }
        sub={
          <>
            Median 24h move <ChangePill value={d.median_change_24h_pct} digits={1} />
          </>
        }
        vizMode="inset"
        viz={
          <div className="flex h-full flex-col justify-end">
            <SegBar
              height={22}
              label={`${n0(d.advancers)} advancers, ${n0(d.decliners)} decliners, ${n0(flat)} unchanged`}
              parts={[
                { value: d.advancers, tone: "up", label: "Advancers" },
                { value: flat, tone: "mid", label: "Unchanged" },
                { value: d.decliners, tone: "down", label: "Decliners" },
              ]}
            />
            <SegLegend
              left={
                <>
                  <b>{n0(d.advancers)}</b> up
                </>
              }
              middle={
                <>
                  <b>{n0(flat)}</b> flat
                </>
              }
              right={
                <>
                  <b>{n0(d.decliners)}</b> down
                </>
              }
            />
          </div>
        }
      />
      <BigFigure
        label="Tracked tokens"
        source="CoinGecko"
        value={n0(d.tracked_tokens)}
        sub="Solana tokens followed by this desk"
        context={
          <dl className="mt-2 grid gap-2 border-t border-line pt-3">
            <div className="flex justify-between gap-3">
              <dt className="text-muted">Total market cap</dt>
              <dd className="num">{formatUsd(d.total_market_cap_usd)}</dd>
            </div>
            <div className="flex justify-between gap-3">
              <dt className="text-muted">Total 24h volume</dt>
              <dd className="num">{formatUsd(d.total_volume_24h_usd)}</dd>
            </div>
          </dl>
        }
      />
    </div>
  );
}
