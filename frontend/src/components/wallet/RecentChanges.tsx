"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { CoinGeckoAttribution } from "@/components/attribution/CoinGeckoAttribution";
import { cardClass } from "@/components/ui/Card";
import { apiClient } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { formatUtc } from "@/lib/report-format";

type Alerts = components["schemas"]["WatchlistAlerts"];

/** "5 min ago", "3 h ago" or "2 d ago"; falls back to the UTC time for anything unparseable. */
export function formatAgo(iso: string, now: number = Date.now()): string {
  const t = new Date(iso).getTime();
  if (Number.isNaN(t)) return formatUtc(iso);
  const mins = Math.max(0, Math.floor((now - t) / 60000));
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins} min ago`;
  if (mins < 60 * 24) return `${Math.floor(mins / 60)} h ago`;
  return `${Math.floor(mins / (60 * 24))} d ago`;
}

export const COVERAGE_NOTE =
  "Alerts cover tokens SID refreshes on a schedule: the tracked set and the most-watched tokens. A newly added token needs a few days of volume history and about a day of liquidity history.";

function CoverageNote() {
  return <p className="mb-2 text-[13px] text-muted">{COVERAGE_NOTE}</p>;
}

/** Volume and liquidity changes on the watched tokens over the last 7 days (stored data only). */
export function RecentChanges() {
  const q = useQuery({
    queryKey: ["watchlist", "alerts"],
    queryFn: () => apiClient<Alerts>("/api/v1/watchlist/alerts"),
  });
  if (q.isPending) return <p className="text-muted">Loading recent changes…</p>;
  if (q.isError) return <p role="alert">Couldn&apos;t load recent changes. Reload to try again.</p>;
  if (q.data.items.length === 0) {
    return (
      <>
        <CoverageNote />
        <p className="text-[15px] text-muted">
          No changes in the last 7 days among the tokens alerts cover.
        </p>
      </>
    );
  }
  return (
    <>
    <CoverageNote />
    <ul className={`${cardClass} divide-y divide-line`} aria-label="Recent changes, newest first">
      {q.data.items.map((a) => (
        <li key={a.id} className="space-y-1 px-4 py-3">
          <p className="text-[15px]">{a.sentence}</p>
          <p className="text-[13px] text-muted">
            <Link href={`/token/${a.mint}`} className="font-medium text-fg hover:underline">
              {a.symbol ?? a.mint}
            </Link>
            {a.name ? ` · ${a.name}` : ""} ·{" "}
            <time dateTime={a.observed_at} title={formatUtc(a.observed_at)}>
              {formatAgo(a.observed_at)}
            </time>
          </p>
        </li>
      ))}
    </ul>
    <CoinGeckoAttribution variant="inline" />
    </>
  );
}
