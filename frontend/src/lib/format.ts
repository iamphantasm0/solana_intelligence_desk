/** Formatting helpers. Every function returns "—" for null, undefined, NaN or ±Infinity. */

export const DASH = "—";

type Maybe = number | null | undefined;

function isValid(n: Maybe): n is number {
  return typeof n === "number" && Number.isFinite(n);
}

const compactFmt = new Intl.NumberFormat("en-US", {
  notation: "compact",
  maximumFractionDigits: 2,
  minimumFractionDigits: 0,
});

const SUFFIXES: [number, string][] = [
  [1e12, "T"],
  [1e9, "B"],
  [1e6, "M"],
];

function compactWithSuffix(abs: number): string | null {
  for (const [limit, suffix] of SUFFIXES) {
    if (abs >= limit) return `${(abs / limit).toFixed(2)}${suffix}`;
  }
  return null;
}

export function formatNumber(n: Maybe, opts: { maximumFractionDigits?: number } = {}): string {
  if (!isValid(n)) return DASH;
  return n.toLocaleString("en-US", {
    maximumFractionDigits: opts.maximumFractionDigits ?? 2,
  });
}

/** 1234567 -> "1.23M", 950 -> "950". */
export function formatCompact(n: Maybe): string {
  if (!isValid(n)) return DASH;
  const abs = Math.abs(n);
  const c = compactWithSuffix(abs);
  if (c) return `${n < 0 ? "-" : ""}${c}`;
  return compactFmt.format(n);
}

/**
 * Currency. Compact at or above 1e6 ($1.23M, $4.56B), grouped with 2 decimals from $1,
 * and significant digits for sub-dollar prices ($0.00001234).
 */
export function formatUsd(n: Maybe, opts: { compact?: boolean } = {}): string {
  if (!isValid(n)) return DASH;
  const sign = n < 0 ? "-" : "";
  const abs = Math.abs(n);
  if (opts.compact !== false) {
    const c = compactWithSuffix(abs);
    if (c) return `${sign}$${c}`;
  }
  if (abs >= 1 || abs === 0) {
    return `${sign}$${abs.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  }
  const leadingZeros = -Math.floor(Math.log10(abs)) - 1;
  const decimals = Math.min(12, Math.max(2, leadingZeros + 4));
  return `${sign}$${abs.toFixed(decimals)}`;
}

const usdShortFmt = new Intl.NumberFormat("en-US", { notation: "compact", maximumSignificantDigits: 3 });

/**
 * Currency for dense tables: 3 significant figures from $1,000 up ($453K, $12.3K, $1.23M),
 * otherwise the same as formatUsd.
 */
export function formatUsdCompact(n: Maybe): string {
  if (!isValid(n)) return DASH;
  const abs = Math.abs(n);
  if (abs < 1000) return formatUsd(n);
  if (abs >= 1e6) return formatUsd(n);
  const body = usdShortFmt.format(abs);
  return `${n < 0 ? "-" : ""}$${body}`;
}

/** Input is already a percentage (12.34 means 12.34%). */
export function formatPct(n: Maybe, opts: { sign?: boolean; digits?: number } = {}): string {
  if (!isValid(n)) return DASH;
  const digits = opts.digits ?? 2;
  const body = `${Math.abs(n).toFixed(digits)}%`;
  if (n < 0 && Number(Math.abs(n).toFixed(digits)) !== 0) return `-${body}`;
  return opts.sign && Number(Math.abs(n).toFixed(digits)) !== 0 ? `+${body}` : body;
}

/** volume_vs_median value (2.0 means double the median): "+200% vs 7-day median". */
export function formatVsMedian(n: Maybe): string {
  if (!isValid(n)) return DASH;
  const pct = Math.round(n * 100);
  const sign = pct > 0 ? "+" : pct < 0 ? "-" : "";
  return `${sign}${Math.abs(pct).toLocaleString("en-US")}% vs 7-day median`;
}

/** Plain ratio to two decimals ("1.25"). */
export function formatRatio(n: Maybe): string {
  return isValid(n) ? n.toFixed(2) : DASH;
}

/** A 0..1 share as a percentage ("62.5%"). */
export function formatShare(n: Maybe): string {
  return isValid(n) ? formatPct(n * 100, { digits: 1 }) : DASH;
}

export function formatRelativeTime(iso: string | null | undefined, now: number = Date.now()): string {
  if (!iso) return DASH;
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return DASH;
  const sec = Math.max(0, Math.round((now - t) / 1000));
  if (sec < 45) return "just now";
  const min = Math.round(sec / 60);
  if (min < 60) return `${min} min ago`;
  const hr = Math.round(min / 60);
  if (hr < 24) return `${hr} h ago`;
  const day = Math.round(hr / 24);
  return `${day} d ago`;
}

/** UTC time of day, e.g. "12:04 UTC". */
export function formatAsOf(iso: string | null | undefined): string {
  if (!iso) return DASH;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return DASH;
  const hh = String(d.getUTCHours()).padStart(2, "0");
  const mm = String(d.getUTCMinutes()).padStart(2, "0");
  return `${hh}:${mm} UTC`;
}

/** "So11111111111111111111111111111111111111112" -> "So11…1112". */
export function shortAddress(addr: string | null | undefined, head = 4, tail = 4): string {
  if (!addr) return DASH;
  if (addr.length <= head + tail + 1) return addr;
  return `${addr.slice(0, head)}…${addr.slice(-tail)}`;
}

/** Display names for GeckoTerminal DEX ids. Keep in step with `_DEX_NAMES` in the backend. */
const DEX_NAMES: Record<string, string> = {
  raydium: "Raydium",
  "raydium-clmm": "Raydium CLMM",
  "raydium-cpmm": "Raydium CPMM",
  orca: "Orca",
  meteora: "Meteora",
  "meteora-dlmm": "Meteora DLMM",
  "meteora-damm-v2": "Meteora DAMM v2",
  pumpswap: "PumpSwap",
  "pump-fun": "Pump.fun",
  phoenix: "Phoenix",
  "lifinity-v2": "Lifinity v2",
};

/** "raydium-clmm" → "Raydium CLMM"; an unknown id is title-cased ("new-dex" → "New Dex"). */
export function formatDex(dex: string | null | undefined): string | null {
  if (!dex) return null;
  if (DEX_NAMES[dex]) return DEX_NAMES[dex];
  if (/[A-Z\s]/.test(dex)) return dex; // already a display name ("Meteora DAMM v2")
  const words = dex.split(/[-_\s]+/).filter(Boolean);
  return words.length ? words.map((w) => w[0].toUpperCase() + w.slice(1)).join(" ") : null;
}
