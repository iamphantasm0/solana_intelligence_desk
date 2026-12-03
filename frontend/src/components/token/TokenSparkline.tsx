"use client";

import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { useHydrated } from "@/lib/use-hydrated";
import type { Series } from "@/lib/api/types";
import { Sparkline, type Tone } from "@/components/ui/viz";

/** The 7-day chart path; shared with the price chart's default range, so both use one request. */
export const sparkPath = (mint: string) => `/api/v1/tokens/${mint}/chart?days=7`;

type Field = "prices" | "market_caps" | "volumes";

/**
 * 7-day sparkline for one series of a token's chart. `tone: "auto"` colours it by the
 * direction of the series itself (last against first).
 */
export function TokenSparkline({ mint, field, tone = "series" }: { mint: string; field: Field; tone?: Tone | "auto" }) {
  const path = sparkPath(mint);
  const query = useQuery({
    queryKey: ["series", path],
    queryFn: ({ signal }) => apiClient<Series>(path, { signal }),
  });
  const hydrated = useHydrated();
  const data = hydrated ? query.data : undefined;
  const values = (data?.[field] ?? []).map((p) => p[1]).filter(Number.isFinite);
  if (values.length < 2) return null;
  const resolved: Tone = tone === "auto" ? (values[values.length - 1] < values[0] ? "down" : "up") : tone;
  return <Sparkline values={values} tone={resolved} fillOpacity={field === "market_caps" ? 0.1 : 0.14} />;
}

/**
 * Daily volume for the last complete UTC days, read from the 7-day series. CoinGecko volumes
 * are rolling 24h totals, so the point nearest each midnight is that day's volume; on-chain
 * candles are per interval, so they are summed by day.
 */
export function dailyVolumes(series: Series | undefined): number[] {
  if (!series) return [];
  const DAY = 86_400_000;
  if (series.source === "onchain_pool_ohlcv") {
    const byDay = new Map<number, number>();
    for (const [t, v] of series.volumes) {
      if (!Number.isFinite(v)) continue;
      const d = Math.floor(t / DAY);
      byDay.set(d, (byDay.get(d) ?? 0) + v);
    }
    const today = Math.floor(Date.now() / DAY);
    return [...byDay.entries()]
      .filter(([d]) => d < today)
      .sort((a, b) => a[0] - b[0])
      .slice(-7)
      .map(([, v]) => v);
  }
  const out: number[] = [];
  const pts = series.volumes;
  if (pts.length === 0) return out;
  const first = Math.ceil(pts[0][0] / DAY) * DAY;
  const last = Math.floor(pts[pts.length - 1][0] / DAY) * DAY;
  for (let m = first; m <= last; m += DAY) {
    let best: [number, number] | null = null;
    for (const p of pts) if (!best || Math.abs(p[0] - m) < Math.abs(best[0] - m)) best = p;
    if (best && Math.abs(best[0] - m) < 3 * 3_600_000) out.push(best[1]);
  }
  return out.slice(-7);
}
