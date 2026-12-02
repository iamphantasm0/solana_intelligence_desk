export const RANGES = ["1D", "7D", "30D", "90D", "1Y"] as const;
export type Range = (typeof RANGES)[number];
export const DEFAULT_RANGE: Range = "7D";

const DAYS: Record<Range, 1 | 7 | 30 | 90 | 365> = { "1D": 1, "7D": 7, "30D": 30, "90D": 90, "1Y": 365 };

/** Parse a `?range=` value; anything unknown falls back to the default. */
export function parseRange(value: string | null | undefined): Range {
  const v = value?.toUpperCase();
  return (RANGES as readonly string[]).includes(v ?? "") ? (v as Range) : DEFAULT_RANGE;
}

export function rangeToDays(range: Range): 1 | 7 | 30 | 90 | 365 {
  return DAYS[range];
}

/** Build the query string for a range; the default range is omitted for clean URLs. */
export function rangeSearch(current: string, range: Range): string {
  const p = new URLSearchParams(current);
  if (range === DEFAULT_RANGE) p.delete("range");
  else p.set("range", range);
  const s = p.toString();
  return s ? `?${s}` : "";
}

export const BASE58_MINT = /^[1-9A-HJ-NP-Za-km-z]{32,44}$/;
