import type { ReactNode } from "react";
import { AnalysisChip } from "@/components/data/AnalysisChip";
import { Unavailable } from "@/components/data/Unavailable";
import { cardClass } from "@/components/ui/Card";
import { MiniBars, SegBar, SegLegend } from "@/components/ui/viz";
import type { BreadthTile, ConcentrationTile, Glance, LiquidityTile, UnusualTile } from "@/lib/api/types";
import { formatShare, formatUsd } from "@/lib/format";
import { cn } from "@/lib/cn";

type Tile = BreadthTile | ConcentrationTile | UnusualTile | LiquidityTile;

function TileFrame({ topic, tile, viz, emptyReason }: { topic: string; tile: Tile | null | undefined; viz?: ReactNode; emptyReason?: string }) {
  return (
    <article
      aria-label={topic}
      data-tile={tile?.id}
      className={cn(cardClass, "flex flex-col px-[18px] pt-4 pb-[18px] lg:min-h-[228px]")}
    >
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-[12.5px] font-normal text-muted">{topic}</h3>
        {tile && <AnalysisChip />}
      </div>
      {!tile ? (
        <Unavailable reason={emptyReason ?? "data_unavailable"} className="mt-3" />
      ) : (
        <>
          <p className="mt-3 text-[19px] leading-[1.25] font-semibold tracking-[-0.01em] text-balance">{tile.state}</p>
          <p className="mt-2.5">
            <span className="num text-[26px] leading-[1.1] font-medium tracking-[-0.02em]">{tile.figure}</span>
            <small className="ml-1.5 text-[13px] text-muted">{tile.figure_note}</small>
          </p>
          <p className="mt-1.5 text-[13px] text-muted">{tile.comparison}</p>
          {tile.caveat && <p className="mt-0.5 text-[13px] text-muted">{tile.caveat}</p>}
          {viz && <div className="mt-auto pt-3.5">{viz}</div>}
        </>
      )}
    </article>
  );
}

function breadthViz(t: BreadthTile) {
  return (
    <>
      <SegBar
        height={22}
        label={`${t.up} rose, ${t.flat} flat, ${t.down} fell`}
        parts={[
          { value: t.up, tone: "up", label: `Rose: ${t.up}` },
          { value: t.flat, tone: "mid", label: `Flat: ${t.flat}` },
          { value: t.down, tone: "down", label: `Fell: ${t.down}` },
        ]}
      />
      <SegLegend
        left={
          <>
            <b>{t.up}</b> up
          </>
        }
        middle={
          <>
            <b>{t.flat}</b> flat
          </>
        }
        right={
          <>
            <b>{t.down}</b> down
          </>
        }
      />
    </>
  );
}

function concentrationViz(t: ConcentrationTile) {
  const top = t.top.slice(0, 5);
  return (
    <>
      <SegBar
        height={22}
        label={`${top.map((r) => `${r.symbol} ${formatShare(r.share)}`).join(", ")}${t.other_count ? `, other ${t.other_count} ${formatShare(t.other_share)}` : ""} of 24h volume`}
        parts={[
          ...top.map((r) => ({ value: r.share, tone: "series" as const, label: `${r.symbol}: ${formatShare(r.share)}` })),
          { value: t.other_share, tone: "dim" as const, label: `Other ${t.other_count}: ${formatShare(t.other_share)}` },
        ]}
      />
      <SegLegend left={top.map((r) => r.symbol).join(", ")} right={t.other_count ? `other ${t.other_count}` : undefined} />
    </>
  );
}

function unusualViz(t: UnusualTile) {
  const bars = t.bars.slice(0, 8);
  if (bars.length === 0) return undefined;
  return (
    <>
      <div className="h-12">
        <MiniBars
          values={bars.map((b) => b.multiple)}
          hollow={bars.map((b) => b.thin_market)}
          maxBarWidth={22}
          gap={6}
          height={48}
          titles={bars.map((b) => `${b.symbol}: ${b.multiple.toFixed(1)}× its median day${b.thin_market ? ", thin market" : ""}`)}
          label={`Volume multiple per token: ${bars.map((b) => `${b.symbol} ${b.multiple.toFixed(1)}×${b.thin_market ? " (thin market)" : ""}`).join(", ")}`}
        />
      </div>
      <SegLegend left={bars.map((b) => b.symbol).join(", ")} right={bars.some((b) => b.thin_market) ? "outline = thin" : undefined} />
    </>
  );
}

function liquidityViz(t: LiquidityTile) {
  if (t.rows.length === 0) return undefined;
  const thr = formatUsd(t.deep_threshold_usd).replace(".00", "");
  return (
    <>
      <div className="h-12">
        <MiniBars
          values={t.rows.map((r) => r.liquidity_usd)}
          tones={t.rows.map((r) => (r.liquidity_usd > t.deep_threshold_usd ? "series" : "mid"))}
          titles={t.rows.map((r) => `${r.symbol}: ${formatUsd(r.liquidity_usd)}`)}
          reference={t.deep_threshold_usd}
          log
          height={48}
          gap={1}
          label={`On-chain liquidity of ${t.rows.length} tokens, largest first, log scale. ${t.deep} above ${thr}.`}
        />
      </div>
      <SegLegend left={`${t.rows.length} tokens, largest first, log scale`} right={`line at ${thr}`} />
    </>
  );
}

/** The four "At a glance" tiles. Each is analysis; a missing tile shows why. */
export function GlanceTiles({ glance }: { glance: Glance | null | undefined }) {
  const g = glance ?? {};
  return (
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <TileFrame topic="Market breadth" tile={g.breadth} viz={g.breadth ? breadthViz(g.breadth) : undefined} />
      <TileFrame
        topic="Where trading is concentrated"
        tile={g.concentration}
        viz={g.concentration ? concentrationViz(g.concentration) : undefined}
      />
      <TileFrame
        topic="Unusual activity"
        tile={g.unusual}
        viz={g.unusual ? unusualViz(g.unusual) : undefined}
        emptyReason="indicators_pending"
      />
      <TileFrame topic="Liquidity depth" tile={g.liquidity} viz={g.liquidity ? liquidityViz(g.liquidity) : undefined} />
    </div>
  );
}
