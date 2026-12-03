"use client";

import { useState, type ReactNode } from "react";
import { cn } from "@/lib/cn";

const FILTERS = [
  { key: "all", label: "All" },
  { key: "market", label: "Market" },
  { key: "onchain", label: "On-chain" },
] as const;
type Key = (typeof FILTERS)[number]["key"];

/**
 * Shows all reading cards, or only the market or on-chain ones. The cards stay server rendered;
 * the filter only sets a data attribute that hides the others.
 */
export function ReadingFilter({ heading, asOf, children }: { heading: ReactNode; asOf?: ReactNode; children: ReactNode }) {
  const [key, setKey] = useState<Key>("all");
  return (
    <>
      <div className="mt-[68px] mb-3 flex flex-wrap items-center justify-between gap-3">
        {heading}
        <div className="flex items-center gap-3.5">
          {asOf && <span className="text-[12.5px] text-muted max-sm:hidden">{asOf}</span>}
          <div role="group" aria-label="Filter readings" className="flex gap-1 rounded-full border border-line p-0.5">
            {FILTERS.map((f) => (
              <button
                key={f.key}
                type="button"
                aria-pressed={key === f.key}
                onClick={() => setKey(f.key)}
                className={cn(
                  "h-7 rounded-full px-3 text-[13px] text-muted hover:text-fg",
                  "aria-pressed:bg-raised aria-pressed:text-fg",
                )}
              >
                {f.label}
              </button>
            ))}
          </div>
        </div>
      </div>
      <div
        data-filter={key}
        className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3 data-[filter=market]:[&>[data-k=onchain]]:hidden data-[filter=onchain]:[&>[data-k=market]]:hidden"
      >
        {children}
      </div>
    </>
  );
}
