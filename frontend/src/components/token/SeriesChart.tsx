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
import type { Series } from "@/lib/api/types";
import { formatUsd } from "@/lib/format";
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
  const { data, isPending, isError, refetch } = useQuery({
    queryKey: ["series", path],
    queryFn: ({ signal }) => apiClient<Series>(path, { signal }),
  });
  const prices = useMemo(() => toPoints(data?.prices), [data]);
  const volumes = useMemo(() => toPoints(data?.volumes), [data]);
  const mode = volumeMode(data?.source);
  const volumeLabel = VOLUME_LABEL[mode];
  const ref = useRef<HTMLDivElement>(null);
  const [hover, setHover] = useState<Readout | null>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el || prices.length === 0) return;
    const grid = cssVar("--chart-grid");
    const axis = cssVar("--chart-axis");
    const line = cssVar("--chart-line");
    const chart = createChart(el, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: "transparent" },
        textColor: axis,
        fontFamily: "var(--font-plex-sans), system-ui, sans-serif",
        fontSize: Number.parseFloat(getComputedStyle(document.body).getPropertyValue("--chart-font-size")) || 11,
        attributionLogo: true,
      },
      grid: { vertLines: { visible: false }, horzLines: { color: grid } },
      rightPriceScale: { borderVisible: false, scaleMargins: { top: 0.08, bottom: 0.28 } },
      timeScale: { borderColor: grid, timeVisible: intraday, secondsVisible: false },
      crosshair: { mode: CrosshairMode.Magnet },
      localization: { priceFormatter: fmtPrice },
    });
    const area = chart.addSeries(AreaSeries, {
      lineColor: line,
      lineWidth: 2,
      topColor: cssVar("--chart-area-top"),
      bottomColor: cssVar("--chart-area-bottom"),
      priceLineVisible: false,
      crosshairMarkerRadius: 4,
      priceFormat: { type: "custom", formatter: fmtPrice, minMove: 1e-10 },
    });
    area.setData(prices.map((p) => ({ time: p.time as UTCTimestamp, value: p.value })));
    const volMap = new Map(volumes.map((v) => [v.time, v.value]));
    if (volumes.length) {
      const add = mode === "bars" ? addVolumeBars : addVolumeLine;
      add(chart, volumes, cssVar("--chart-volume"));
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

  return (
    <div>
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs text-muted">
        <span data-testid="chart-source">Source: {data ? SOURCE_LABEL[data.source] : "…"}</span>
        {data && <AsOfBadge asOf={data.as_of} stale={data.stale} />}
      </div>
      {isPending && (
        <div aria-busy="true" aria-label="Loading chart" className="h-[320px] animate-pulse rounded-sm bg-hover" />
      )}
      {isError && (
        <div role="alert" className="flex h-[320px] flex-col items-center justify-center gap-2 rounded-sm border border-dashed border-line-strong bg-sunken text-center">
          <p>Chart data temporarily unavailable</p>
          <button type="button" onClick={() => refetch()} className="rounded-sm border border-line px-3 py-1 text-[13px] hover:bg-hover">
            Retry
          </button>
        </div>
      )}
      {data && prices.length === 0 && (
        <div role="status" className="flex h-[320px] items-center justify-center rounded-sm border border-dashed border-line-strong bg-sunken text-muted">
          No price history available for this range
        </div>
      )}
      {prices.length > 0 && (
        <>
          <p className="mb-1 h-5 text-[13px]" aria-live="off" data-testid="chart-readout">
            {shown && (
              <>
                <span className="text-muted">{dateFmt.format(shown.time * 1000)} UTC</span>
                <span className="mx-2 font-medium">{formatUsd(shown.price, { compact: false })}</span>
                {shown.volume != null && <span className="text-muted">{volumeLabel} {formatUsd(shown.volume)}</span>}
              </>
            )}
          </p>
          <div ref={ref} role="img" aria-label={`${label} price and volume chart`} data-testid="price-chart" className="h-[320px] w-full" />
          <details className="mt-2 text-xs text-muted">
            <summary className="cursor-pointer select-none">View data table</summary>
            <div className="mt-2 max-h-48 overflow-auto">
              <table className="w-full text-left">
                <thead>
                  <tr>
                    <th className="py-1 font-medium">Time (UTC)</th>
                    <th className="py-1 text-right font-medium">Price</th>
                    <th className="py-1 text-right font-medium">{volumeLabel}</th>
                  </tr>
                </thead>
                <tbody>
                  {prices.slice(-48).reverse().map((p) => (
                    <tr key={p.time} className="border-t border-line">
                      <td className="py-1">{dateFmt.format(p.time * 1000)}</td>
                      <td className="py-1 text-right">{formatUsd(p.value, { compact: false })}</td>
                      <td className="py-1 text-right">{formatUsd(volumes.find((v) => v.time === p.time)?.value)}</td>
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
