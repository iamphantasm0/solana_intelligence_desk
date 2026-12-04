"""Normalised domain models and the pure functions that build them from raw CoinGecko JSON.

Every numeric field is nullable: CoinGecko sends nulls, numeric strings (some with 100+
digits), "0" and occasionally garbage. Nothing here raises on bad numbers and nothing emits
NaN or Infinity.
"""

import math
from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Any, Literal

import base58
from pydantic import BaseModel, ConfigDict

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


def schema_optional(*names: str) -> Callable[[dict[str, Any]], None]:
    """Publish fields as optional: out of ``required`` and without a ``default`` (generated
    TypeScript treats a property with a default as always present). The API always sends them;
    fields added later stay optional for clients and fixtures written before them."""

    def edit(schema: dict[str, Any]) -> None:
        required = schema.get("required")
        if isinstance(required, list):
            schema["required"] = [n for n in required if n not in names]
        for name in names:
            prop = (schema.get("properties") or {}).get(name)
            if isinstance(prop, dict):
                prop.pop("default", None)

    return edit


class Metric(BaseModel):
    value: float | None = None
    reason: str | None = None
    source: str | None = None


class Statement(BaseModel):
    """One sentence: a ``fact`` states numbers, an ``analysis`` interprets them. In a report,
    ``refs`` are keys of ``ReportPayload.values``."""

    kind: Literal["fact", "analysis"]
    text: str
    refs: list[str] = []
    # Ids into ``ReportPayload.evidence`` (schema v3); empty on token-page sentences and v1/v2.
    evidence: list[str] = []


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
    # CoinGecko category flags (daily registry job); None = not known for this token.
    is_stablecoin: bool | None = None
    is_yield_stable: bool | None = None
    # Tokenized treasury, money-market fund or credit token (CoinGecko categories).
    is_stable_value: bool | None = None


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


# -- insights (plain-language sentences computed from the data) -------------------------------

StablecoinMode = Literal["exclude", "include"]
SolDay = Literal["up", "down", "flat"]
SolGroupId = Literal["below", "with", "above"]
# dollar stablecoin, yield-bearing dollar token, or other stable-value token
StableKind = Literal["dollar", "yield", "value"]


class InsightPopulation(BaseModel):
    """The one token set every overview count uses."""

    stablecoins: StablecoinMode
    tracked_tokens: int  # tracked rows with market data, before any exclusion
    stablecoins_detected: int
    stablecoins_excluded: int  # 0 when stablecoins are included
    tokens: int  # tracked_tokens - stablecoins_excluded (SOL included)
    movers: int  # tokens other than SOL with a 24h change: headline, breadth, vs SOL
    label: str  # e.g. "62 tracked tokens besides SOL, 11 stablecoins excluded"


class GlanceTile(BaseModel):
    kind: Literal["analysis"] = "analysis"
    state: str
    figure: str
    figure_note: str
    comparison: str
    caveat: str | None = None


class BreadthTile(GlanceTile):
    id: Literal["breadth"] = "breadth"
    up: int
    flat: int
    down: int
    n: int
    median_change_24h_pct: float | None = None
    sol_change_24h_pct: float | None = None


class ShareRow(BaseModel):
    mint: str
    symbol: str
    share: float


class ConcentrationTile(GlanceTile):
    id: Literal["concentration"] = "concentration"
    n: int
    total_volume_usd: float
    top5_share: float
    top: list[ShareRow]  # at most 5, largest first
    other_count: int
    other_share: float


class MultipleRow(BaseModel):
    mint: str
    symbol: str
    multiple: float  # 24h volume / 7-day median day
    thin_market: bool


class UnusualTile(GlanceTile):
    model_config = ConfigDict(json_schema_extra=schema_optional("market_wide"))

    id: Literal["unusual"] = "unusual"
    n: int
    base: int  # tokens with a volume_vs_median value
    thin: int
    bars: list[MultipleRow]  # at most 8, largest multiple first
    market_wide: bool = False  # volume surged across the market (see methodology)


class LiquidityRow(BaseModel):
    mint: str
    symbol: str
    liquidity_usd: float


class LiquidityTile(GlanceTile):
    id: Literal["liquidity"] = "liquidity"
    n: int
    deep: int
    no_data: int
    median_usd: float | None = None
    deep_threshold_usd: float
    rows: list[LiquidityRow]  # every token with liquidity, largest first


class Glance(BaseModel):
    """Each tile is null when no token has its input."""

    breadth: BreadthTile | None = None
    concentration: ConcentrationTile | None = None
    unusual: UnusualTile | None = None
    liquidity: LiquidityTile | None = None


class SolRelativeRow(BaseModel):
    mint: str
    symbol: str
    change_24h_pct: float
    rel_pts: float  # change_24h_pct - SOL's change_24h_pct
    group: SolGroupId


class SolRelativeGroup(BaseModel):
    id: SolGroupId
    label: str
    note: str
    count: int
    top: list[SolRelativeRow]  # at most 5
    more: int


class SolRelative(BaseModel):
    lead: str
    answer: Statement
    day: SolDay
    sol_change_24h_pct: float
    band_pts: float
    n: int
    groups: list[SolRelativeGroup]  # below, with, above
    rows: list[SolRelativeRow]  # every token, for the dot chart


class UnusualRow(BaseModel):
    model_config = ConfigDict(json_schema_extra=schema_optional("standout"))

    mint: str
    symbol: str
    name: str
    image_url: str | None = None
    multiple: float
    volume_vs_median: float
    volume_24h_usd: float | None = None
    change_24h_pct: float | None = None
    liquidity_usd: float | None = None
    thin_market: bool  # liquidity known and under $250K
    stablecoin: StableKind | None = None
    standout: bool = False  # multiple well above the market's (SOL's or the median)


class UnusualInsight(BaseModel):
    model_config = ConfigDict(json_schema_extra=schema_optional("market_wide"))

    answer: Statement
    n: int
    base: int
    thin: int
    rows: list[UnusualRow]
    market_wide: bool = False
    reference_multiple: float | None = None  # SOL's multiple, else the median multiple


class MoneyRow(BaseModel):
    mint: str
    symbol: str
    name: str
    image_url: str | None = None
    volume_share: float
    volume_24h_usd: float
    change_24h_pct: float | None = None
    volume_vs_median: float | None = None
    liquidity_usd: float | None = None


class MoneyInsight(BaseModel):
    answer: Statement
    n: int
    total_volume_usd: float
    rows: list[MoneyRow]  # top 10 by volume


class PoolInsightRow(BaseModel):
    address: str
    name: str | None = None
    dex: str | None = None
    volume_24h_usd: float | None = None
    reserve_usd: float | None = None
    buys_24h: int | None = None
    sells_24h: int | None = None
    created_at: datetime | None = None
    age_days: float | None = None
    new_pool: bool
    turnover: float | None = None  # volume_24h_usd / reserve_usd
    thin_pool: bool


class PoolsInsight(BaseModel):
    answer: Statement
    n: int
    n_new: int
    n_hot: int
    buys_led: int
    rows: list[PoolInsightRow]  # by 24h volume, largest first


CardId = Literal[
    "sol_price",
    "sol_volume",
    "change_24h",
    "unusual_volume",
    "biggest_gain",
    "biggest_loss",
    "trending_volume",
    "trending_buys_sells",
    "dex_liquidity",
]


class CardTakeaway(BaseModel):
    id: CardId
    statement: Statement


class OverviewInsights(BaseModel):
    population: InsightPopulation
    headline: Statement | None = None
    subline: Statement | None = None
    glance: Glance
    sol_relative: SolRelative | None = None
    unusual: UnusualInsight | None = None  # null until volume baselines exist
    money: MoneyInsight | None = None
    pools: PoolsInsight | None = None
    cards: list[CardTakeaway]  # a card whose inputs are missing has no takeaway


class ContextLine(BaseModel):
    text: str
    rank: int
    of: int


class TokenContext(BaseModel):
    """Where the token's headline figures sit among the non-stablecoin tracked tokens, plus the
    comparison values the read uses. Rank lines are null when the token is not tracked."""

    tracked: bool = False
    population: int | None = None
    change_24h: ContextLine | None = None
    market_cap: ContextLine | None = None
    volume_24h: ContextLine | None = None
    dex_volume_24h: ContextLine | None = None
    sol_change_24h_pct: float | None = None
    sol_change_7d_pct: float | None = None
    top_pool_volume_share: float | None = None
    dex_volume_share: float | None = None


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
    insights: Section[OverviewInsights] = Section[OverviewInsights](reason="data_unavailable")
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
    model_config = ConfigDict(json_schema_extra=schema_optional("read", "context"))

    meta: TokenMeta
    market: MarketQuote | None = None
    onchain: OnchainStats | None = None
    indicators: dict[str, Metric] = {}
    liquidity: LiquiditySummary | None = None
    links: TokenLinks
    notices: list[str] = []
    read: list[Statement] = []
    context: TokenContext = TokenContext()
    as_of: datetime | None = None
    stale: bool = False


class BundleTrade(BaseModel):
    """One stored trade of the token, cited as evidence in a report."""

    tx_hash: str
    wallet: str
    kind: Literal["buy", "sell"]
    volume_usd: float
    block_time: datetime
    source: str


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
    wallets: "TokenWallets | None" = None
    depth: "TokenDepth | None" = None
    trades: list[BundleTrade] = []  # the largest trades in the wallets window (evidence)


# -- research reports ------------------------------------------------------------------------

# 2 adds an optional first "summary" section; 3 adds wallets/depth sections and ``evidence``.
# Stored v1 and v2 payloads stay valid (every new field has a default).
REPORT_SCHEMA_VERSION = 3


class ReportSubject(BaseModel):
    mint: str
    symbol: str
    name: str
    coingecko_id: str | None = None
    image_url: str | None = None


class ReportTable(BaseModel):
    columns: list[str]
    rows: list[list[str | float | None]]


class ReportSection(BaseModel):
    id: str
    heading: str
    statements: list[Statement]
    table: ReportTable | None = None


class EvidenceItem(BaseModel):
    """A thing a statement rests on. ``id`` is deterministic: ``trade:<tx>``,
    ``wallet:<addr>:holder`` or ``wallet:<addr>:trader`` (older reports: ``wallet:<addr>``),
    ``pool:<addr>``, ``quote:<size_usd>``, ``source:<key>``. ``ref`` is the tx hash, address,
    pool address, quoted mint or URL it points at."""

    id: str
    kind: Literal["trade", "wallet", "pool", "quote", "source"]
    label: str
    ref: str
    observed_at: datetime | None = None
    source: str


class ReportPayload(BaseModel):
    schema_version: Literal[1, 2, 3] = 3
    title: str
    subject: ReportSubject
    generated_at: datetime
    data_as_of: datetime
    components_as_of: dict[str, datetime]
    methodology_version: str
    sources: dict[str, str]
    values: dict[str, float | str | None]
    sections: list[ReportSection]
    evidence: list[EvidenceItem] = []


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


# -- wallets on a token page -----------------------------------------------------------------


class WalletFlow(BaseModel):
    """One wallet's trades of the token in the sampled window (USD at trade time)."""

    address: str
    buys: int
    sells: int
    buy_usd: float
    sell_usd: float
    net_usd: float  # buy_usd - sell_usd


class TraderSummary(BaseModel):
    """Who traded the token in the latest trades CoinGecko returns (a short window)."""

    trade_count: int
    distinct_wallets: int
    buyer_wallets: int  # wallets with at least one buy
    net_buyer_wallets: int
    net_seller_wallets: int
    total_buy_usd: float
    total_sell_usd: float
    top5_buy_share: float | None = None  # fraction of buy USD from the five largest buyers
    window_start: datetime | None = None
    window_end: datetime | None = None
    wallets: list[WalletFlow] = []  # the largest wallets by USD traded (at most 10)


class TraderRow(BaseModel):
    """One of CoinGecko's top traders. PnL figures are CoinGecko's own, all-time, and can be
    wrong for individual wallets; nothing is derived from them."""

    address: str
    label: str | None = None
    realized_pnl_usd: float | None = None
    unrealized_pnl_usd: float | None = None
    buys: int | None = None
    sells: int | None = None
    buy_usd: float | None = None
    sell_usd: float | None = None
    explorer_url: str


class HolderRow(BaseModel):
    rank: int
    address: str
    label: str | None = None
    percentage: float | None = None  # percent of supply (12.7 = 12.7%)
    amount: float | None = None
    value_usd: float | None = None
    explorer_url: str


class HolderSummary(BaseModel):
    top10_pct: float | None = None  # percent points of supply
    top40_pct: float | None = None
    holders: list[HolderRow] = []
    last_updated_at: datetime | None = None


class TokenWallets(BaseModel):
    activity: TraderSummary | None = None
    top_traders: list[TraderRow] = []
    holders: HolderSummary | None = None
    read: list[Statement] = []
    unavailable: dict[str, str] = {}
    as_of: datetime
    stale: bool = False


# -- market depth ----------------------------------------------------------------------------


class AmmDepth(BaseModel):
    """The constant-product estimate for one sell size. Numbers exist only when status is ok."""

    status: Literal["ok", "unsupported_pool_model", "no_reserves"]
    output_usd: float | None = None
    cost_pct: float | None = None  # all-in shortfall vs the pool's spot price, pool fee included


class RouteDepth(BaseModel):
    """Jupiter's quote (an estimate, not a guaranteed fill). ``stale`` rows carry the numbers of
    an older quote, dated by ``quoted_at``."""

    status: Literal["ok", "no_route", "unavailable", "stale"]
    output_usd: float | None = None
    cost_pct: float | None = None  # all-in: 1 - USD value out / USD value in, fees included
    hops: int | None = None
    quoted_at: datetime | None = None


class DepthRow(BaseModel):
    size_usd: float
    amm: AmmDepth
    route: RouteDepth
    difference_pts: float | None = None  # route cost_pct minus model cost_pct, percentage points


class DepthPool(BaseModel):
    address: str
    dex: str | None = None
    model: Literal["constant_product", "unsupported"]
    fee: float | None = None  # fraction (0.003 = 0.30%)
    fee_source: Literal["pool", "documented_default", "estimated_third_party"] | None = None


class TokenDepth(BaseModel):
    sizes_usd: list[float]
    quote_asset: Literal["USDC"] = "USDC"
    rows: list[DepthRow]
    pool: DepthPool | None = None
    read: list[Statement] = []
    quoted_at: datetime | None = None
    as_of: datetime
    stale: bool = False


TokenBundle.model_rebuild()  # resolves the forward references to TokenWallets and TokenDepth


# -- wallet profile --------------------------------------------------------------------------


class WalletActivity(BaseModel):
    """What the wallet did in the last 7 days, from the trades CoinGecko returned (USD at
    trade time). Nothing here is PnL."""

    trades_7d: int
    tokens_7d: int
    pools_7d: int
    first_seen_window: datetime | None = None  # earliest trade seen in the window
    last_trade_at: datetime | None = None
    buy_usd_7d: float
    sell_usd_7d: float
    net_usd_7d: float  # buy_usd_7d - sell_usd_7d
    median_trade_usd: float | None = None


class WalletTag(BaseModel):
    """A behaviour observed in the window, with the transactions that support it."""

    tag: Literal["accumulator", "distributor", "frequent_trader", "large_trader", "early_entrant"]
    window: str
    evidence_count: int  # trades supporting the tag; may exceed len(evidence)
    evidence: list[str]  # tx hashes, most recent first (at most 10)
    subject_mint: str | None = None
    subject_symbol: str | None = None


class WalletTokenFlow(BaseModel):
    """One token in the wallet's 7-day trades."""

    mint: str
    symbol: str | None = None
    trades: int
    buy_usd: float
    sell_usd: float
    net_usd: float


class WalletPnlToken(BaseModel):
    """CoinGecko's all-time figures for one token. Passed through, never computed by SID."""

    mint: str
    symbol: str | None = None
    name: str | None = None
    realized_pnl_usd: float | None = None
    unrealized_pnl_usd: float | None = None
    buys: int | None = None
    sells: int | None = None
    buy_usd: float | None = None
    sell_usd: float | None = None


class WalletPnl(BaseModel):
    """All-time PnL as CoinGecko reports it. Can be wrong for individual wallets."""

    total_realized_usd: float | None = None
    total_unrealized_usd: float | None = None
    tokens: list[WalletPnlToken] = []


class WalletTrade(BaseModel):
    tx_hash: str
    mint: str
    symbol: str | None = None
    kind: Literal["buy", "sell"]
    volume_usd: float
    block_time: datetime
    pool_address: str | None = None
    explorer_url: str


class WalletCoverage(BaseModel):
    window: Literal["7d"] = "7d"
    trades_seen: int
    source: Literal["coingecko_wallet_trades"] = "coingecko_wallet_trades"
    truncated: bool = False  # a full page came back: older trades in the window were cut off
    note: str


class CoTraderToken(BaseModel):
    mint: str
    symbol: str | None = None


class CoTraderEvidence(BaseModel):
    tx_hash: str
    explorer_url: str


class CoTraderRow(BaseModel):
    """A wallet seen trading the same tokens within 10 minutes of this wallet. Co-timing only."""

    address: str
    explorer_url: str
    tokens: list[CoTraderToken]
    token_count: int
    paired_trades: int
    evidence: list[CoTraderEvidence]


class WalletProfile(BaseModel):
    address: str
    explorer_url: str
    activity: WalletActivity
    tags: list[WalletTag] = []
    token_activity: list[WalletTokenFlow] = []  # the most-traded tokens (at most 10)
    pnl: WalletPnl | None = None
    recent_trades: list[WalletTrade] = []  # newest first, at most 25
    coverage: WalletCoverage
    co_traders: list[CoTraderRow] = []  # seen trading alongside, from stored trades
    read: list[Statement] = []
    unavailable: dict[str, str] = {}
    as_of: datetime
    stale: bool = False
