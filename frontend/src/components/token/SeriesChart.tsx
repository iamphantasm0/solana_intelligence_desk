"use client";

import { useQuery } from "@tanstack/react-query";
import {
  AreaSeries,
  ColorType,
  CrosshairMode,
  createChart,
  type UTCTimestamp,
} from "lightweight-charts";
import { useEffect, useMemo, useRef, useState } from "react";
import { AsOfBadge } from "@/components/data/AsOfBadge";
import { apiClient } from "@/lib/api/client";
import { useHydrated } from "@/lib/use-hydrated";
import type { Series } from "@/lib/api/types";
import { formatUsd } from "@/lib/format";
import { buttonClass } from "@/components/ui/Message";
import { LegendKey } from "@/components/ui/viz";
import { addVolumeBars, addVolumeLine } from "./VolumeBars";
import { VOLUME_LABEL, volumeMode } from "./volumeMode";

export const SOURCE_LABEL: Record<Series["source"], string> = {
  coingecko_market_chart: "CoinGecko market chart",
  onchain_pool_ohlcv: "On-chain: top DEX pool OHLCV",
};

type Point = { time: number; value: number };

/** Chart data: ms timestamps to unique ascending seconds. */
export function toPoints(raw: [number, number][] | null | undefined): Point[] {
  const byTime = new Map<number, number>();
  for (const [ms, v] of raw ?? []) {
    if (Number.isFinite(ms) && Number.isFinite(v)) byTime.set(Math.floor(ms / 1000), v);
  }
  return [...byTime.entries()].sort((a, b) => a[0] - b[0]).map(([time, value]) => ({ time, value }));
}

/** Resolve a design token to a concrete colour (canvas cannot use var()). */
function cssVar(name: string): string {
  const probe = document.createElement("span");
  probe.style.color = `var(${name})`;
  document.body.appendChild(probe);
  const v = getComputedStyle(probe).color;
  probe.remove();
  return v;
}

/** "rgb(r, g, b)" with an alpha channel. */
export function withAlpha(rgb: string, alpha: number): string {
  const m = rgb.match(/rgba?\(\s*(\d+)[,\s]+(\d+)[,\s]+(\d+)/);
  return m ? `rgba(${m[1]}, ${m[2]}, ${m[3]}, ${alpha})` : rgb;
}

/** The mono figure face, resolved from the next/font variable on <html>. */
function monoFamily(): string {
  const v = getComputedStyle(document.documentElement).getPropertyValue("--font-plex-mono").trim();
  return v ? `${v}, ui-monospace, monospace` : "ui-monospace, monospace";
}

/** Price line colour: gain or loss over the shown range. */
export function priceTone(points: { value: number }[]): "up" | "down" {
  if (points.length < 2) return "up";
  return points[points.length - 1].value < points[0].value ? "down" : "up";
}

/** Axis/readout price; clamps float noise around zero. */
const fmtPrice = (p: number) => formatUsd(Math.abs(p) < 1e-12 ? 0 : p, { compact: false });

const dateFmt = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
  timeZone: "UTC",
});

type Props = {
  /** Relative `/api/v1/...` path returning a `Series`. */
  path: string;
  /** Short chart name for accessibility. */
  label: string;
  /** Hourly or intraday data: show times on the axis. */
  intraday?: boolean;
};

type Readout = { time: number; price: number; volume: number | null };

export function SeriesChart({ path, label, intraday = true }: Props) {
  const query = useQuery({
    queryKey: ["series", path],
    queryFn: ({ signal }) => apiClient<Series>(path, { signal }),
  });
  // Until hydrated, render as the server did (no data), even if the query cache is warm.
  const hydrated = useHydrated();
  const data = hydrated ? query.data : undefined;
  const isPending = !hydrated || query.isPending;
  const isError = hydrated && query.isError;
  const refetch = query.refetch;
  const prices = useMemo(() => toPoints(data?.prices), [data]);
  const volumes = useMemo(() => toPoints(data?.volumes), [data]);
  const mode = volumeMode(data?.source);
  const volumeLabel = VOLUME_LABEL[mode];
  const ref = useRef<HTMLDivElement>(null);
  const [hover, setHover] = useState<Readout | null>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el || prices.length === 0) return;
    const grid = cssVar("--line");
    const axis = cssVar("--muted");
    const line = cssVar(`--${priceTone(prices)}`);
    const chart = createChart(el, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: "transparent" },
        textColor: axis,
        fontFamily: monoFamily(),
        fontSize: 11,
        attributionLogo: true,
      },
      grid: { vertLines: { visible: false }, horzLines: { color: grid } },
      rightPriceScale: { borderVisible: false, scaleMargins: { top: 0.08, bottom: 0.3 } },
      timeScale: { borderColor: grid, timeVisible: intraday, secondsVisible: false },
      crosshair: {
        mode: CrosshairMode.Magnet,
        vertLine: { color: axis, style: 2, labelBackgroundColor: cssVar("--raised") },
        horzLine: { color: axis, style: 2, labelBackgroundColor: cssVar("--raised") },
      },
      localization: { priceFormatter: fmtPrice },
    });
    const area = chart.addSeries(AreaSeries, {
      lineColor: line,
      lineWidth: 2,
      topColor: withAlpha(line, 0.1),
      bottomColor: withAlpha(line, 0),
      priceLineVisible: false,
      crosshairMarkerRadius: 4,
      crosshairMarkerBorderColor: cssVar("--surface"),
      crosshairMarkerBorderWidth: 2,
      priceFormat: { type: "custom", formatter: fmtPrice, minMove: 1e-10 },
    });
    area.setData(prices.map((p) => ({ time: p.time as UTCTimestamp, value: p.value })));
    const volMap = new Map(volumes.map((v) => [v.time, v.value]));
    if (volumes.length) {
      const series = cssVar("--series");
      if (mode === "bars") addVolumeBars(chart, volumes, withAlpha(series, 0.55));
      else addVolumeLine(chart, volumes, series);
    }
    chart.timeScale().fitContent();
    chart.subscribeCrosshairMove((param) => {
      const t = param.time as number | undefined;
      const d = param.seriesData.get(area) as { value?: number } | undefined;
      if (t == null || d?.value == null) setHover(null);
      else setHover({ time: t, price: d.value, volume: volMap.get(t) ?? null });
    });
    return () => chart.remove();
  }, [prices, volumes, intraday, mode]);

  const last = prices[prices.length - 1];
  const shown: Readout | null = hover ?? (last ? { time: last.time, price: last.value, volume: volumes.at(-1)?.value ?? null } : null);

  const tone = priceTone(prices);
  const box = "flex h-[300px] flex-col items-center justify-center gap-2 rounded-[10px] border border-dashed border-line bg-bg/60 text-center sm:h-[380px]";

  return (
    <div>
      <div className="mb-2 flex flex-wrap items-center justify-between gap-x-4 gap-y-1.5 text-[12.5px] text-muted">
        <div className="flex flex-wrap gap-x-4 gap-y-1" aria-label="Legend">
          <span>
            <LegendKey tone={tone} />
            Price
          </span>
          {volumes.length > 0 && (
            <span>
              <LegendKey tone="series" />
              {volumeLabel}
            </span>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <span data-testid="chart-source">Source: {data ? SOURCE_LABEL[data.source] : "…"}</span>
          {data && <AsOfBadge asOf={data.as_of} stale={data.stale} />}
        </div>
      </div>
      {isPending && (
        <div aria-busy="true" aria-label="Loading chart" className="h-[300px] animate-pulse rounded-[10px] bg-raised motion-reduce:animate-none sm:h-[380px]" />
      )}
      {isError && (
        <div role="alert" className={box}>
          <p>Chart data temporarily unavailable</p>
          <button type="button" onClick={() => refetch()} className={buttonClass("secondary")}>
            Retry
          </button>
        </div>
      )}
      {data && prices.length === 0 && (
        <div role="status" className={`${box} text-muted`}>
          No price history available for this range
        </div>
      )}
      {prices.length > 0 && (
        <>
          <p className="num mb-1 h-5 truncate text-[12.5px]" aria-live="off" data-testid="chart-readout">
            {shown && (
              <>
                <span className="text-muted">{dateFmt.format(shown.time * 1000)} UTC</span>
                <span className="mx-2 font-medium text-fg">{formatUsd(shown.price, { compact: false })}</span>
                {shown.volume != null && (
                  <span className="text-muted">
                    {volumeLabel} {formatUsd(shown.volume)}
                  </span>
                )}
              </>
            )}
          </p>
          <div
            ref={ref}
            role="img"
            aria-label={`${label} price and volume chart`}
            data-testid="price-chart"
            className="h-[300px] w-full sm:h-[380px]"
          />
          <details className="mt-2 text-xs text-muted">
            <summary className="w-fit cursor-pointer rounded-sm select-none hover:text-fg">View data table</summary>
            <div className="mt-2 max-h-56 overflow-auto">
              <table className="tbl">
                <thead>
                  <tr>
                    <th scope="col">Time (UTC)</th>
                    <th scope="col" data-numeric="">
                      Price
                    </th>
                    <th scope="col" data-numeric="">
                      {volumeLabel}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {prices
                    .slice(-48)
                    .reverse()
                    .map((p) => (
                      <tr key={p.time}>
                        <td>{dateFmt.format(p.time * 1000)}</td>
                        <td data-numeric="">{formatUsd(p.value, { compact: false })}</td>
                        <td data-numeric="">{formatUsd(volMapFor(volumes).get(p.time))}</td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          </details>
        </>
      )}
    </div>
  );
}

const volMaps = new WeakMap<Point[], Map<number, number>>();
function volMapFor(volumes: Point[]): Map<number, number> {
  let m = volMaps.get(volumes);
  if (!m) {
    m = new Map(volumes.map((v) => [v.time, v.value]));
    volMaps.set(volumes, m);
  }
  return m;
}
