"""Normalised domain models and the pure functions that build them from raw CoinGecko JSON.

Every numeric field is nullable: CoinGecko sends nulls, numeric strings (some with 100+
digits), "0" and occasionally garbage. Nothing here raises on bad numbers and nothing emits
NaN or Infinity.
"""

import math
from collections.abc import Mapping
from datetime import datetime
from typing import Any, Literal

import base58
from pydantic import BaseModel

SOLANA_ADDRESS_MIN_LEN = 32
SOLANA_ADDRESS_MAX_LEN = 44


def to_float(v: Any) -> float | None:
    """Parse a CoinGecko numeric (number, numeric string or null). Bad input gives None."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, str):
        v = v.strip()
        if not v:
            return None
    try:
        f = float(v)
    except (ValueError, TypeError, OverflowError):
        return None
    return f if math.isfinite(f) else None


def to_int(v: Any) -> int | None:
    f = to_float(v)
    return None if f is None else int(f)


def is_solana_address(s: str) -> bool:
    """True for a base58 string that decodes to exactly 32 bytes (length 32-44)."""
    if not isinstance(s, str) or not SOLANA_ADDRESS_MIN_LEN <= len(s) <= SOLANA_ADDRESS_MAX_LEN:
        return False
    try:
        return len(base58.b58decode(s)) == 32
    except ValueError:
        return False


class Metric(BaseModel):
    value: float | None = None
    reason: str | None = None
    source: str | None = None


class MarketQuote(BaseModel):
    coingecko_id: str
    price_usd: float | None = None
    market_cap_usd: float | None = None
    volume_24h_usd: float | None = None
    change_24h_pct: float | None = None
    change_7d_pct: float | None = None
    market_cap_rank: int | None = None
    image_url: str | None = None


class TopPool(BaseModel):
    address: str
    name: str | None = None
    dex: str | None = None
    reserve_usd: float | None = None
    volume_24h_usd: float | None = None
    buys_24h: int | None = None
    sells_24h: int | None = None


class OnchainStats(BaseModel):
    price_usd: float | None = None
    volume_24h_usd: float | None = None
    liquidity_usd: float | None = None
    top_pool: TopPool | None = None


# wSOL is the quote asset of most Solana pools, so spam pools inflate its on-chain reserves.
BASE_ASSET_MINTS: frozenset[str] = frozenset({"So11111111111111111111111111111111111111112"})
BASE_ASSET_ONCHAIN_NOTICE = (
    "On-chain liquidity is not meaningful for SOL, the base asset of most Solana pools"
)


def suppress_base_asset_onchain(mint: str, stats: OnchainStats | None) -> OnchainStats | None:
    """Drop liquidity and top pool for a base asset; price and volume are kept."""
    if stats is None or mint not in BASE_ASSET_MINTS:
        return stats
    return stats.model_copy(update={"liquidity_usd": None, "top_pool": None})


class TokenRow(BaseModel):
    mint: str
    coingecko_id: str | None = None
    symbol: str
    name: str
    image_url: str | None = None
    market: MarketQuote | None = None
    onchain: OnchainStats | None = None
    market_as_of: datetime | None = None
    onchain_as_of: datetime | None = None
    # Tracked rows only: volume_vs_median and dex_volume_to_liquidity.
    indicators: dict[str, Metric] = {}


class PoolRow(BaseModel):
    address: str
    name: str | None = None
    dex: str | None = None
    base_mint: str | None = None
    quote_mint: str | None = None
    price_usd: float | None = None
    reserve_usd: float | None = None
    volume_24h_usd: float | None = None
    buys_24h: int | None = None
    sells_24h: int | None = None
    created_at: datetime | None = None


class Series(BaseModel):
    prices: list[tuple[int, float]]
    volumes: list[tuple[int, float]]
    market_caps: list[tuple[int, float]] | None = None
    source: Literal["coingecko_market_chart", "onchain_pool_ohlcv"]
    as_of: datetime | None = None
    stale: bool = False


class Page[T](BaseModel):
    items: list[T]
    page: int
    per_page: int
    total: int
    as_of: datetime | None = None
    stale: bool = False


SectionReason = Literal["data_unavailable", "indicators_pending", "not_listed_on_coingecko"]


class Section[T](BaseModel):
    """One independently-degrading part of a response: ``data`` is null with a ``reason``
    when it cannot be served."""

    data: T | None = None
    reason: SectionReason | None = None
    as_of: datetime | None = None
    stale: bool = False


class EcosystemStats(BaseModel):
    tracked_tokens: int
    total_market_cap_usd: float | None = None
    total_volume_24h_usd: float | None = None
    advancers: int
    decliners: int
    median_change_24h_pct: float | None = None


class Overview(BaseModel):
    sol: Section[TokenRow]
    ecosystem: Section[EcosystemStats]
    gainers: Section[list[TokenRow]]
    losers: Section[list[TokenRow]]
    unusual_volume: Section[list[TokenRow]]
    trending_pools: Section[list[PoolRow]]
    as_of: datetime | None = None
    stale: bool = False


class SearchToken(BaseModel):
    mint: str
    symbol: str
    name: str
    image_url: str | None = None
    market_cap_rank: int | None = None
    tracking: Literal["core", "watch", "none"]


class SearchPool(BaseModel):
    address: str
    name: str | None = None
    dex: str | None = None
    reserve_usd: float | None = None


class SearchResults(BaseModel):
    query: str
    kind: Literal["address", "text"]
    tokens: list[SearchToken]
    pools: list[SearchPool]


class PoolDetail(PoolRow):
    base_symbol: str | None = None
    quote_symbol: str | None = None
    as_of: datetime | None = None
    stale: bool = False


class TokenMeta(BaseModel):
    mint: str
    coingecko_id: str | None = None
    symbol: str
    name: str
    image_url: str | None = None
    description: str | None = None
    categories: list[str] = []


class TokenLinks(BaseModel):
    homepage: str | None = None
    twitter: str | None = None
    telegram: str | None = None
    explorer_solscan: str | None = None
    geckoterminal: str | None = None
    coingecko: str | None = None


class LiquiditySummary(BaseModel):
    """Liquidity of the token's pools list (``tokens/{mint}/pools``), the same pool set that
    feeds ``top_pool_share`` and ``buy_sell_ratio``. ``total_usd`` is the sum of those pools'
    reserves, not the token-level ``total_reserve_in_usd``."""

    total_usd: float | None = None
    pool_count: int = 0
    top_pool: TopPool | None = None
    top_pool_share: float | None = None


class TokenDetail(BaseModel):
    meta: TokenMeta
    market: MarketQuote | None = None
    onchain: OnchainStats | None = None
    indicators: dict[str, Metric] = {}
    liquidity: LiquiditySummary | None = None
    links: TokenLinks
    notices: list[str] = []
    as_of: datetime | None = None
    stale: bool = False


class TokenBundle(BaseModel):
    """Everything a report needs, fetched once through the token page's services. A component
    that failed is None/empty and its reason is recorded in ``unavailable``."""

    meta: TokenMeta
    detail: TokenDetail | None = None
    chart_30d: Series | None = None
    pools: list[PoolRow] = []  # top 10 by reserve
    indicators: dict[str, Metric] = {}
    components_as_of: dict[str, datetime] = {}
    sources: dict[str, str] = {}
    unavailable: dict[str, str] = {}


# -- research reports ------------------------------------------------------------------------

REPORT_SCHEMA_VERSION = 1


class ReportSubject(BaseModel):
    mint: str
    symbol: str
    name: str
    coingecko_id: str | None = None
    image_url: str | None = None


class Statement(BaseModel):
    kind: Literal["fact", "analysis"]
    text: str
    refs: list[str] = []  # keys of ReportPayload.values


class ReportTable(BaseModel):
    columns: list[str]
    rows: list[list[str | float | None]]


class ReportSection(BaseModel):
    id: str
    heading: str
    statements: list[Statement]
    table: ReportTable | None = None


class ReportPayload(BaseModel):
    schema_version: Literal[1] = 1
    title: str
    subject: ReportSubject
    generated_at: datetime
    data_as_of: datetime
    components_as_of: dict[str, datetime]
    methodology_version: str
    sources: dict[str, str]
    values: dict[str, float | str | None]
    sections: list[ReportSection]


class StoredReport(BaseModel):
    slug: str
    payload: ReportPayload


class ReportSummary(BaseModel):
    slug: str
    title: str
    subject: ReportSubject
    generated_at: datetime
    data_as_of: datetime


# -- normalisers -----------------------------------------------------------------------------


def normalise_market_row(raw: Mapping[str, Any]) -> MarketQuote:
    return MarketQuote(
        coingecko_id=str(raw["id"]),
        price_usd=to_float(raw.get("current_price")),
        market_cap_usd=to_float(raw.get("market_cap")),
        volume_24h_usd=to_float(raw.get("total_volume")),
        change_24h_pct=to_float(
            raw.get(
                "price_change_percentage_24h_in_currency", raw.get("price_change_percentage_24h")
            )
        ),
        change_7d_pct=to_float(raw.get("price_change_percentage_7d_in_currency")),
        market_cap_rank=to_int(raw.get("market_cap_rank")),
        image_url=raw.get("image") or None,
    )


def _id_tail(jsonapi_id: Any) -> str | None:
    """'solana_<address>' -> '<address>'."""
    if not isinstance(jsonapi_id, str):
        return None
    return jsonapi_id.split("_", 1)[1] if "_" in jsonapi_id else jsonapi_id


def _rel_id(obj: Mapping[str, Any], rel: str) -> str | None:
    data = ((obj.get("relationships") or {}).get(rel) or {}).get("data")
    return data.get("id") if isinstance(data, Mapping) else None


def _parse_dt(v: Any) -> datetime | None:
    if not isinstance(v, str):
        return None
    try:
        return datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        return None


def normalise_pool(raw: Mapping[str, Any]) -> PoolRow:
    """Normalise one JSON:API pool object (``{id, attributes, relationships}``)."""
    a = raw.get("attributes") or {}
    h24 = (a.get("transactions") or {}).get("h24") or {}
    return PoolRow(
        address=str(a.get("address") or _id_tail(raw.get("id")) or ""),
        name=a.get("name"),
        dex=_rel_id(raw, "dex"),
        base_mint=_id_tail(_rel_id(raw, "base_token")),
        quote_mint=_id_tail(_rel_id(raw, "quote_token")),
        price_usd=to_float(a.get("base_token_price_usd")),
        reserve_usd=to_float(a.get("reserve_in_usd")),
        volume_24h_usd=to_float((a.get("volume_usd") or {}).get("h24")),
        buys_24h=to_int(h24.get("buys")),
        sells_24h=to_int(h24.get("sells")),
        created_at=_parse_dt(a.get("pool_created_at")),
    )


def to_top_pool(pool: PoolRow) -> TopPool:
    return TopPool(
        address=pool.address,
        name=pool.name,
        dex=pool.dex,
        reserve_usd=pool.reserve_usd,
        volume_24h_usd=pool.volume_24h_usd,
        buys_24h=pool.buys_24h,
        sells_24h=pool.sells_24h,
    )


def normalise_onchain_token(raw: Mapping[str, Any], pools: Mapping[str, PoolRow]) -> OnchainStats:
    a = raw.get("attributes") or {}
    top_id = None
    top = ((raw.get("relationships") or {}).get("top_pools") or {}).get("data")
    if isinstance(top, list) and top and isinstance(top[0], Mapping):
        top_id = top[0].get("id")
    pool = pools.get(top_id) if top_id else None
    return OnchainStats(
        price_usd=to_float(a.get("price_usd")),
        volume_24h_usd=to_float((a.get("volume_usd") or {}).get("h24")),
        liquidity_usd=to_float(a.get("total_reserve_in_usd")),
        top_pool=to_top_pool(pool) if pool else None,
    )


def normalise_multi(raw: Mapping[str, Any]) -> dict[str, OnchainStats]:
    """tokens/multi?include=top_pools -> {mint: OnchainStats}.

    Each token's first ``relationships.top_pools`` entry is joined to ``included[]``. Addresses
    the upstream omitted are simply absent from the result.
    """
    pools: dict[str, PoolRow] = {}
    for inc in raw.get("included") or []:
        if isinstance(inc, Mapping) and inc.get("type") == "pool" and inc.get("id"):
            pools[inc["id"]] = normalise_pool(inc)
    out: dict[str, OnchainStats] = {}
    for tok in raw.get("data") or []:
        addr = (tok.get("attributes") or {}).get("address") or _id_tail(tok.get("id"))
        if addr:
            out[str(addr)] = normalise_onchain_token(tok, pools)
    return out


def normalise_pairs(raw: Any) -> list[tuple[int, float]]:
    """``[[ts_ms, value], ...]`` -> ascending ``[(ts_ms, value)]``; malformed points are dropped."""
    out: list[tuple[int, float]] = []
    for pt in raw if isinstance(raw, list) else []:
        if not isinstance(pt, list | tuple) or len(pt) < 2:
            continue
        ts, val = to_int(pt[0]), to_float(pt[1])
        if ts is not None and val is not None:
            out.append((ts, val))
    out.sort(key=lambda p: p[0])
    return out


def normalise_candles(
    ohlcv_list: Any, days: int | None = None
) -> tuple[list[tuple[int, float]], list[tuple[int, float]]]:
    """GeckoTerminal candles (newest first, ``[ts_s, o, h, l, c, v]``) -> ascending
    ``(prices, volumes)`` in unix ms, price = close. With ``days``, keep only candles within
    that many days of the newest one. A candle without a volume contributes a price only."""
    candles: list[tuple[int, float, float | None]] = []
    for c in ohlcv_list if isinstance(ohlcv_list, list) else []:
        if not isinstance(c, list | tuple) or len(c) < 5:
            continue
        ts, close = to_int(c[0]), to_float(c[4])
        if ts is None or close is None:
            continue
        candles.append((ts, close, to_float(c[5]) if len(c) > 5 else None))
    candles.sort(key=lambda c: c[0])
    if days is not None and candles:
        cutoff = candles[-1][0] - days * 86400
        candles = [c for c in candles if c[0] > cutoff]
    prices = [(ts * 1000, close) for ts, close, _ in candles]
    volumes = [(ts * 1000, vol) for ts, _, vol in candles if vol is not None]
    return prices, volumes
