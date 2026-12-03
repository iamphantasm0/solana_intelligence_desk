export const SORTS = ["market_cap", "volume_24h", "change_24h", "volume_vs_median", "dex_vol_liq"] as const;
export const ORDERS = ["asc", "desc"] as const;

export type DiscoverSort = (typeof SORTS)[number];
export type DiscoverOrder = (typeof ORDERS)[number];

export type DiscoverParams = {
  sort: DiscoverSort;
  order: DiscoverOrder;
  page: number;
  per_page: number;
};

export const DEFAULT_PARAMS: DiscoverParams = {
  sort: "market_cap",
  order: "desc",
  page: 1,
  per_page: 50,
};

const MAX_PER_PAGE = 100;
const MAX_PAGE = 10_000;

type Raw = Record<string, string | string[] | undefined>;

function first(v: string | string[] | undefined): string | undefined {
  return Array.isArray(v) ? v[0] : v;
}

function toInt(v: string | string[] | undefined, fallback: number, min: number, max: number): number {
  const s = first(v);
  if (s === undefined || !/^-?\d+$/.test(s.trim())) return fallback;
  const n = Number.parseInt(s, 10);
  if (!Number.isFinite(n)) return fallback;
  return Math.min(max, Math.max(min, n));
}

/** Validate and clamp untrusted search params so a bad value never reaches the API. */
export function parseDiscoverParams(raw: Raw): DiscoverParams {
  const sort = first(raw.sort);
  const order = first(raw.order);
  return {
    sort: (SORTS as readonly string[]).includes(sort ?? "") ? (sort as DiscoverSort) : DEFAULT_PARAMS.sort,
    order: (ORDERS as readonly string[]).includes(order ?? "") ? (order as DiscoverOrder) : DEFAULT_PARAMS.order,
    page: toInt(raw.page, DEFAULT_PARAMS.page, 1, MAX_PAGE),
    per_page: toInt(raw.per_page, DEFAULT_PARAMS.per_page, 1, MAX_PER_PAGE),
  };
}

/** Page URL for the given state; defaults are omitted to keep URLs short. */
export function discoverHref(p: DiscoverParams): string {
  const q = new URLSearchParams();
  if (p.sort !== DEFAULT_PARAMS.sort) q.set("sort", p.sort);
  if (p.order !== DEFAULT_PARAMS.order) q.set("order", p.order);
  if (p.page !== DEFAULT_PARAMS.page) q.set("page", String(p.page));
  if (p.per_page !== DEFAULT_PARAMS.per_page) q.set("per_page", String(p.per_page));
  const s = q.toString();
  return s ? `/discover?${s}` : "/discover";
}

export function apiQuery(p: DiscoverParams): string {
  return new URLSearchParams({
    sort: p.sort,
    order: p.order,
    page: String(p.page),
    per_page: String(p.per_page),
  }).toString();
}
