"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useId, useState } from "react";
import { CoinGeckoAttribution } from "@/components/attribution/CoinGeckoAttribution";
import { AsOfBadge } from "@/components/data/AsOfBadge";
import { type Column, DataTable } from "@/components/data/DataTable";
import { Statement } from "@/components/reports/Statement";
import { Card, CardSkeleton } from "@/components/ui/Card";
import { LegendKey, toneVar } from "@/components/ui/viz";
import { apiClient } from "@/lib/api/client";
import type { DepthPool, DepthRow, TokenDepth } from "@/lib/api/types";
import { DASH, formatDex, formatPct, formatUsd } from "@/lib/format";

export const DEPTH_TITLE = "What would selling it return?";
const TITLE = DEPTH_TITLE;
export const MIN_USD = 10;
export const MAX_USD = 1_000_000;
const DEBOUNCE_MS = 600;

/** "$10K" style size labels for the standard and custom sizes. */
export function sizeLabel(usd: number): string {
  if (usd >= 1_000_000) return `$${+(usd / 1_000_000).toFixed(1)}M`;
  if (usd >= 1_000) return `$${+(usd / 1_000).toFixed(1)}K`;
  return `$${usd}`;
}

/** "Quoted at 12:04:09 UTC" time of day from an ISO timestamp. */
export function formatQuotedAt(iso: string | null | undefined): string {
  if (!iso) return DASH;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return DASH;
  return `${d.toISOString().slice(11, 19)} UTC`;
}

const FEE_SOURCE: Record<NonNullable<DepthPool["fee_source"]>, string> = {
  pool: "from the pool",
  documented_default: "documented default",
  estimated_third_party: "estimated",
};

function modelLabel(pool: DepthPool | null | undefined): string {
  if (!pool || pool.model !== "constant_product") return "Model: not available for this token";
  const dex = formatDex(pool.dex);
  const fee =
    pool.fee != null && pool.fee_source
      ? `, fee ${formatPct(pool.fee * 100, { digits: 2 })}, ${FEE_SOURCE[pool.fee_source]}`
      : "";
  return `Model: constant-product pool${dex ? ` (${dex}${fee})` : fee ? ` (${fee.slice(2)})` : ""}`;
}

function ammCell(row: DepthRow) {
  const { amm } = row;
  if (amm.status === "ok") {
    return (
      <span>
        {formatPct(amm.cost_pct, { digits: 1 })} <span className="text-muted">({formatUsd(amm.output_usd)})</span>
      </span>
    );
  }
  if (amm.status === "unsupported_pool_model") return <span className="text-muted">Pool type not modelled</span>;
  return <span className="text-muted">No reserve data</span>;
}

function routeCell(row: DepthRow) {
  const { route } = row;
  if (route.status === "ok" || route.status === "stale") {
    return (
      <span>
        {formatPct(route.cost_pct, { digits: 1 })} <span className="text-muted">({formatUsd(route.output_usd)})</span>
        {route.status === "stale" && (
          <span className="ml-1.5 rounded-md border border-line bg-raised px-1.5 text-[11.5px] font-semibold">
            Stale, quoted {formatQuotedAt(route.quoted_at)}
          </span>
        )}
      </span>
    );
  }
  if (route.status === "no_route") return <span className="text-muted">No route found</span>;
  return <span className="text-muted">Quote unavailable</span>;
}

function hopsCell(row: DepthRow) {
  const { route } = row;
  if ((route.status !== "ok" && route.status !== "stale") || route.hops == null) return DASH;
  return `${route.hops} ${route.hops === 1 ? "hop" : "hops"}`;
}

function feeNote(pool: DepthPool | null | undefined): string | null {
  if (!pool || pool.model !== "constant_product" || pool.fee == null || !pool.fee_source) return null;
  return `fee ${formatPct(pool.fee * 100, { digits: 2 })}, ${FEE_SOURCE[pool.fee_source]}`;
}

const makeColumns = (pool: DepthPool | null | undefined): Column<DepthRow>[] => [
  { key: "size", header: "Sell size", numeric: true, cell: (r) => sizeLabel(r.size_usd) },
  { key: "amm", header: (
      <>
        Model: all-in cost, including fees (output)
        {feeNote(pool) && <span className="block text-[11.5px] font-normal text-muted">{feeNote(pool)}</span>}
      </>
    ), numeric: true, cell: ammCell },
  { key: "route", header: "Jupiter quote: all-in cost, including fees (output)", numeric: true, cell: routeCell },
  { key: "hops", header: "Route", numeric: true, cell: hopsCell },
  {
    key: "diff",
    header: "Quote minus model (points)",
    numeric: true,
    cell: (r) =>
      r.difference_pts == null ? DASH : `${r.difference_pts > 0 ? "+" : r.difference_pts < 0 ? "-" : ""}${Math.abs(r.difference_pts).toFixed(1)} pts`,
  },
];

type Pt = { x: number; y: number };

/** All-in cost (%) against sell size (log scale), one line per method that has numbers. */
function CostChart({ rows }: { rows: DepthRow[] }) {
  const amm: Pt[] = [];
  const route: Pt[] = [];
  for (const r of rows) {
    const x = Math.log10(r.size_usd);
    if (r.amm.status === "ok" && r.amm.cost_pct != null) amm.push({ x, y: Math.max(0, r.amm.cost_pct) });
    if ((r.route.status === "ok" || r.route.status === "stale") && r.route.cost_pct != null)
      route.push({ x, y: Math.max(0, r.route.cost_pct) });
  }
  const all = [...amm, ...route];
  if (all.length < 2 || (amm.length < 2 && route.length < 2)) return null;
  const w = 320;
  const h = 120;
  const pad = { l: 8, r: 8, t: 8, b: 8 };
  const xs = rows.map((r) => Math.log10(r.size_usd));
  const x0 = Math.min(...xs);
  const x1 = Math.max(...xs);
  const yMax = Math.max(...all.map((p) => p.y), 0.1);
  const sx = (x: number) => pad.l + ((x - x0) / (x1 - x0 || 1)) * (w - pad.l - pad.r);
  const sy = (y: number) => h - pad.b - (y / yMax) * (h - pad.t - pad.b);
  const path = (pts: Pt[]) => pts.map((p, i) => `${i ? "L" : "M"}${sx(p.x).toFixed(1)},${sy(p.y).toFixed(1)}`).join("");
  const line = (pts: Pt[], tone: "series" | "mid") =>
    pts.length >= 2 ? (
      <g>
        <path d={path(pts)} fill="none" style={{ stroke: toneVar(tone) }} strokeWidth={2} vectorEffect="non-scaling-stroke" />
        {pts.map((p) => (
          <circle key={p.x} cx={sx(p.x)} cy={sy(p.y)} r={2.5} style={{ fill: toneVar(tone) }} />
        ))}
      </g>
    ) : null;
  return (
    <figure className="my-0">
      <svg
        viewBox={`0 0 ${w} ${h}`}
        width="100%"
        height={h}
        role="img"
        aria-label={`All-in cost against sell size, up to ${formatPct(yMax, { digits: 1 })}`}
        preserveAspectRatio="none"
        className="block max-w-xl"
      >
        <line x1={pad.l} x2={w - pad.r} y1={h - pad.b} y2={h - pad.b} style={{ stroke: "var(--line)" }} />
        {line(amm, "mid")}
        {line(route, "series")}
      </svg>
      <figcaption className="mt-1 flex flex-wrap gap-x-4 text-xs text-muted">
        <span>
          <LegendKey tone="mid" />
          Model
        </span>
        <span>
          <LegendKey tone="series" />
          Jupiter quote
        </span>
        <span>All-in cost against sell size ({sizeLabel(rows[0].size_usd)} to {sizeLabel(rows[rows.length - 1].size_usd)}, log scale)</span>
      </figcaption>
    </figure>
  );
}

/** Parse the custom-size text: whole USD between the API's bounds, else null. */
export function parseCustomUsd(text: string): number | null {
  const t = text.trim().replace(/[,\s]/g, "").replace(/^\$/, "");
  if (!/^\d+$/.test(t)) return null;
  const n = Number(t);
  return n >= MIN_USD && n <= MAX_USD ? n : null;
}

type Figure = { output: number; cost: number };
export type ExitFigure = {
  /** The headline: the pool model on CoinGecko reserves when it has numbers, else Jupiter's quote. */
  main: Figure & { source: string };
  /** Jupiter's quote beside the pool model, as a cross-check. Null when Jupiter is the headline or has no number. */
  check: (Figure & { stale: boolean }) | null;
};

function routeFigure(row: DepthRow): (Figure & { stale: boolean }) | null {
  const r = row.route;
  if ((r.status === "ok" || r.status === "stale") && r.output_usd != null && r.cost_pct != null) {
    return { output: r.output_usd, cost: r.cost_pct, stale: r.status === "stale" };
  }
  return null;
}

const AMM_GAP: Record<DepthRow["amm"]["status"], string> = {
  ok: "",
  unsupported_pool_model: "pool type not modelled",
  no_reserves: "no reserve data",
};

/**
 * The figure for one size. SID's own pool model on CoinGecko reserves leads, with Jupiter's quote as
 * a cross-check. Where the pool can't be modelled, Jupiter's quote stands in and says why. Neither: null.
 */
export function exitFigure(row: DepthRow): ExitFigure | null {
  const a = row.amm;
  const route = routeFigure(row);
  if (a.status === "ok" && a.output_usd != null && a.cost_pct != null) {
    return { main: { output: a.output_usd, cost: a.cost_pct, source: "pool model on CoinGecko reserves" }, check: route };
  }
  if (route) {
    const quote = route.stale ? "earlier Jupiter quote" : "Jupiter quote";
    const gap = AMM_GAP[a.status] || "pool model unavailable";
    return { main: { output: route.output, cost: route.cost, source: `${quote} (${gap})` }, check: null };
  }
  return null;
}

/** Up to two headline sizes: $1K and $10K when present, else the first two rows with a number. */
function headlineRows(rows: DepthRow[]): { row: DepthRow; fig: ExitFigure }[] {
  const withFig = rows.flatMap((row) => {
    const fig = exitFigure(row);
    return fig ? [{ row, fig }] : [];
  });
  const preferred = withFig.filter((x) => x.row.size_usd === 1_000 || x.row.size_usd === 10_000);
  return (preferred.length ? preferred : withFig).slice(0, 2);
}

const dollars = (n: number) => `$${Math.round(n).toLocaleString("en-US")}`;

/** What a sale of each headline size returns now, and its exit cost. Numbers only, no verdict. */
function ExitFigures({ rows }: { rows: DepthRow[] }) {
  const items = headlineRows(rows);
  if (!items.length) return null;
  return (
    <dl data-testid="exit-figures" className="mb-4 grid gap-3 sm:grid-cols-2">
      {items.map(({ row, fig }) => (
        <div key={row.size_usd} className="rounded-lg border border-line px-3.5 py-2.5">
          <dt className="text-[12.5px] text-muted">Selling {sizeLabel(row.size_usd)} at once returns about</dt>
          <dd className="num mt-0.5 font-serif text-[26px] leading-tight">{dollars(fig.main.output)}</dd>
          <dd className="text-[12.5px] text-muted">
            <span className="num font-semibold text-fg">{formatPct(fig.main.cost, { digits: 1 })}</span> exit cost ·{" "}
            {fig.main.source}
          </dd>
          {fig.check && (
            <dd data-testid="exit-check" className="mt-1 text-[12px] text-muted">
              {fig.check.stale ? "Earlier Jupiter quote" : "Jupiter quote"}, which can route across venues:{" "}
              <span className="num">{dollars(fig.check.output)}</span> ({formatPct(fig.check.cost, { digits: 1 })})
            </dd>
          )}
        </div>
      ))}
    </dl>
  );
}

/** The section for a response already in hand (the container below fetches it). */
export function LiquidityDepthView({
  data,
  customInput,
}: {
  data: TokenDepth;
  /** Rendered under the table: the custom-size field. */
  customInput?: React.ReactNode;
}) {
  const { rows, pool } = data;
  const anyRoute = rows.some((r) => r.route.status === "ok" || r.route.status === "stale");
  const anyAmm = rows.some((r) => r.amm.status === "ok");
  const allRoutesDown = rows.length > 0 && rows.every((r) => r.route.status === "unavailable");
  const allNoRoute = rows.length > 0 && rows.every((r) => r.route.status === "no_route");
  const staleRoute = rows.some((r) => r.route.status === "stale");
  return (
    <Card
      id="liquidity-depth"
      title={TITLE}
      aside={<AsOfBadge asOf={data.as_of} stale={data.stale} />}
      footer={
        <div className="grid gap-1.5">
          <CoinGeckoAttribution variant="inline" onchain />
          <p className="text-xs text-muted">Quotes by Jupiter, requested for price only.</p>
        </div>
      }
    >
      <ExitFigures rows={rows} />
      {data.read.length > 0 && (
        <ul className="mb-4 grid gap-x-8 gap-y-3 md:grid-cols-2">
          {data.read.map((s, i) => (
            <Statement key={i} statement={s} />
          ))}
        </ul>
      )}
      {!anyAmm && !anyRoute && (
        <p role="status" className="mb-3 text-sm text-muted">
          No depth estimate is available for this token right now.
        </p>
      )}
      {allRoutesDown && (
        <p role="status" className="mb-3 text-[13px] text-muted">
          Jupiter quotes are unavailable at the moment.
        </p>
      )}
      {allNoRoute && (
        <p role="status" className="mb-3 text-[13px] text-muted">
          Jupiter found no route for these sizes.
        </p>
      )}
      {staleRoute && (
        <p role="status" className="mb-3 text-[13px] text-muted">
          Jupiter is slow to respond, so rows marked Stale show an earlier quote.
        </p>
      )}
      <CostChart rows={rows} />
      <DataTable
        className="mt-3"
        caption="Estimated all-in cost of selling standard sizes at once"
        columns={makeColumns(pool)}
        rows={rows}
        rowKey={(r) => String(r.size_usd)}
      />
      <div className="mt-3 grid gap-1 text-[12.5px] text-muted">
        <p>
          <span className="font-semibold text-fg">Quoted at {formatQuotedAt(data.quoted_at)}</span>
          {" · "}Quote by Jupiter: an estimate, not a guaranteed fill
        </p>
        <p>
          {modelLabel(pool)}. Exit cost (all-in cost) is the shortfall against the token&apos;s CoinGecko price before the sale, fees included.
        </p>
      </div>
      {customInput && <div className="mt-4">{customInput}</div>}
    </Card>
  );
}

function CustomSize({ value, onCommit }: { value: number | null; onCommit: (n: number | null) => void }) {
  const id = useId();
  const [text, setText] = useState(value == null ? "" : String(value));
  const parsed = parseCustomUsd(text);
  const invalid = text.trim() !== "" && parsed == null;
  useEffect(() => {
    const t = setTimeout(() => {
      if (text.trim() === "") onCommit(null);
      else if (parsed != null) onCommit(parsed);
    }, DEBOUNCE_MS);
    return () => clearTimeout(t);
  }, [text, parsed, onCommit]);
  return (
    <div>
      <label htmlFor={id} className="text-[13px] font-semibold">
        Add a size to compare (USD)
      </label>
      <div className="mt-1 flex items-center gap-2">
        <span aria-hidden="true" className="text-muted">
          $
        </span>
        <input
          id={id}
          inputMode="numeric"
          autoComplete="off"
          value={text}
          onChange={(e) => setText(e.target.value)}
          aria-invalid={invalid || undefined}
          aria-describedby={`${id}-hint`}
          placeholder="25000"
          className="num h-9 w-36 rounded-lg border border-line bg-surface px-2.5 text-sm"
        />
      </div>
      <p id={`${id}-hint`} role={invalid ? "alert" : undefined} className="mt-1 text-xs text-muted">
        {invalid
          ? `Enter a whole number of dollars from ${MIN_USD.toLocaleString("en-US")} to ${MAX_USD.toLocaleString("en-US")}.`
          : `From $${MIN_USD} to $${MAX_USD.toLocaleString("en-US")}. Estimates only, nothing is sent or placed.`}
      </p>
    </div>
  );
}

export function LiquidityDepth({ mint }: { mint: string }) {
  const [usd, setUsd] = useState<number | null>(null);
  const { data, isPending, isError } = useQuery({
    queryKey: ["token-depth", mint, usd],
    queryFn: ({ signal }) =>
      apiClient<TokenDepth>(`/api/v1/tokens/${mint}/depth${usd != null ? `?usd=${usd}` : ""}`, { signal }),
    staleTime: 30_000,
    placeholderData: (prev) => prev,
  });
  if (isPending) return <CardSkeleton title={TITLE} rows={4} />;
  if (isError || !data) {
    return (
      <Card title={TITLE} footer={<CoinGeckoAttribution variant="inline" onchain />}>
        <p role="status" className="text-sm text-muted">
          Depth data is temporarily unavailable.
        </p>
      </Card>
    );
  }
  return <LiquidityDepthView data={data} customInput={<CustomSize value={usd} onCommit={setUsd} />} />;
}
