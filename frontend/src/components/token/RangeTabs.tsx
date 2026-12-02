"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { RANGES, parseRange, rangeSearch, type Range } from "@/lib/chart-range";
import { cn } from "@/lib/cn";

/** Presentational tabs; the URL mapping lives in `useRange`. */
export function RangeTabsView({ value, onChange }: { value: Range; onChange: (r: Range) => void }) {
  return (
    <div role="tablist" aria-label="Chart range" className="inline-flex rounded-sm border border-line">
      {RANGES.map((r) => (
        <button
          key={r}
          type="button"
          role="tab"
          aria-selected={r === value}
          onClick={() => onChange(r)}
          className={cn(
            "px-2.5 py-1 text-xs first:rounded-l-sm last:rounded-r-sm",
            r === value ? "bg-accent-soft text-accent" : "text-muted hover:bg-hover hover:text-fg",
          )}
        >
          {r}
        </button>
      ))}
    </div>
  );
}

/** Range state backed by the `?range=` URL param. */
export function useRange(): [Range, (r: Range) => void] {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const range = parseRange(params.get("range"));
  const set = (r: Range) => router.replace(`${pathname}${rangeSearch(params.toString(), r)}`, { scroll: false });
  return [range, set];
}

export function RangeTabs() {
  const [range, set] = useRange();
  return <RangeTabsView value={range} onChange={set} />;
}
