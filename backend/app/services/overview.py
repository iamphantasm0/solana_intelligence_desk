"""Overview: assembled from the tracked core rows (no per-request upstream calls) plus the
cached trending-pools call. Every section degrades independently."""

import statistics
from datetime import UTC, datetime

import structlog
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.metrics import is_unusual
from app.coingecko import (
    POLICIES,
    CoinGeckoClient,
    UpstreamBadRequest,
    UpstreamBudgetExceeded,
    UpstreamUnavailable,
)
from app.domain.schemas import (
    BASE_ASSET_MINTS,
    EcosystemStats,
    Overview,
    OverviewInsights,
    PoolRow,
    Section,
    StablecoinMode,
    TokenRow,
    normalise_pool,
)
from app.insights.overview import build_overview_insights
from app.services.indicators import attach_indicators, row_volume
from app.services.registry import WSOL_MINT
from app.services.tracked import (
    MARKET_POLICY,
    ONCHAIN_POLICY,
    load_tokens,
    read_tracked,
    tracked_age,
    tracked_is_stale,
)

log = structlog.get_logger(__name__)

MIN_LIQUIDITY_USD = 50_000.0
MOVERS = 5
UNUSUAL_LIMIT = 10
TRENDING_LIMIT = 10


TokenSection = Section[TokenRow]
TokensSection = Section[list[TokenRow]]
EcosystemSection = Section[EcosystemStats]
PoolsSection = Section[list[PoolRow]]
InsightsSection = Section[OverviewInsights]


def _unavailable[S: Section](kind: type[S], as_of: datetime | None = None) -> S:  # type: ignore[type-arg]
    return kind(data=None, reason="data_unavailable", as_of=as_of)


def _usable(built_at: datetime | None, policy: str, now: datetime) -> bool:
    return built_at is not None and (now - built_at).total_seconds() <= POLICIES[policy].max_stale


def _ecosystem(rows: list[TokenRow]) -> EcosystemStats:
    with_market = [r.market for r in rows if r.market is not None]
    caps = [m.market_cap_usd for m in with_market if m.market_cap_usd is not None]
    vols = [m.volume_24h_usd for m in with_market if m.volume_24h_usd is not None]
    changes = [m.change_24h_pct for m in with_market if m.change_24h_pct is not None]
    return EcosystemStats(
        tracked_tokens=len(with_market),
        total_market_cap_usd=sum(caps) if caps else None,
        total_volume_24h_usd=sum(vols) if vols else None,
        advancers=sum(1 for c in changes if c > 0),
        decliners=sum(1 for c in changes if c < 0),
        median_change_24h_pct=statistics.median(changes) if changes else None,
    )


def _movers(rows: list[TokenRow]) -> tuple[list[TokenRow], list[TokenRow]]:
    """Top 5 up (change > 0) and down (change < 0) by 24h change among rows with at least $50k
    on-chain liquidity; either list can be shorter than 5. A row without on-chain data never
    qualifies, except base assets (SOL), which pass the floor because they are obviously liquid."""

    def liquid(r: TokenRow) -> bool:
        if r.mint in BASE_ASSET_MINTS:
            return True
        return (
            r.onchain is not None
            and r.onchain.liquidity_usd is not None
            and r.onchain.liquidity_usd >= MIN_LIQUIDITY_USD
        )

    eligible = [
        r
        for r in rows
        if r.market is not None and r.market.change_24h_pct is not None and liquid(r)
    ]

    def change(r: TokenRow) -> float:
        assert r.market is not None and r.market.change_24h_pct is not None
        return r.market.change_24h_pct

    gainers = sorted((r for r in eligible if change(r) > 0), key=change, reverse=True)
    losers = sorted((r for r in eligible if change(r) < 0), key=change)
    return gainers[:MOVERS], losers[:MOVERS]


def _unusual(rows: list[TokenRow]) -> list[TokenRow]:
    """Tracked rows flagged unusual (value >= 1.0 and volume >= $100k), biggest first."""

    def value(r: TokenRow) -> float:
        m = r.indicators.get("volume_vs_median")
        assert m is not None and m.value is not None
        return m.value

    flagged = [
        r
        for r in rows
        if (m := r.indicators.get("volume_vs_median")) is not None
        and is_unusual(m.value, row_volume(r))
    ]
    return sorted(flagged, key=value, reverse=True)[:UNUSUAL_LIMIT]


async def _trending(client: CoinGeckoClient) -> PoolsSection:
    try:
        cached = await client.trending_pools()
    except (UpstreamUnavailable, UpstreamBudgetExceeded, UpstreamBadRequest) as exc:
        log.warning("overview_section_failed", section="trending_pools", error=type(exc).__name__)
        return _unavailable(PoolsSection)
    raw = (cached.data or {}).get("data") or []
    pools = [normalise_pool(p) for p in raw if isinstance(p, dict)][:TRENDING_LIMIT]
    return PoolsSection(data=pools, as_of=cached.as_of, stale=cached.stale)


async def build_overview(
    redis: Redis,
    session: AsyncSession,
    client: CoinGeckoClient,
    now: datetime | None = None,
    stablecoins: StablecoinMode = "exclude",
) -> Overview:
    now = now or datetime.now(UTC)
    tokens = await load_tokens(session, "core")
    rows = await read_tracked(redis, "core", tokens, now)
    await attach_indicators(session, rows, now)
    age = await tracked_age(redis, "core")
    market_at, onchain_at = age["market"], age["onchain"]
    market_ok = _usable(market_at, MARKET_POLICY["core"], now)
    onchain_ok = _usable(onchain_at, ONCHAIN_POLICY["core"], now)
    market_stale = (
        market_ok and market_at is not None and tracked_is_stale("core", "market", market_at, now)
    )
    onchain_stale = (
        onchain_ok
        and onchain_at is not None
        and tracked_is_stale("core", "onchain", onchain_at, now)
    )

    sol: TokenSection
    ecosystem: EcosystemSection
    gainers: TokensSection
    losers: TokensSection
    unusual: TokensSection
    if not market_ok:
        # Too old to serve as values: say so, with the last update time.
        sol = _unavailable(TokenSection, market_at)
        ecosystem = _unavailable(EcosystemSection, market_at)
        gainers = _unavailable(TokensSection, market_at)
        losers = _unavailable(TokensSection, market_at)
        unusual = _unavailable(TokensSection, market_at)
    else:
        sol_row = next((r for r in rows if r.mint == WSOL_MINT), None)
        sol = (
            TokenSection(data=sol_row, as_of=market_at, stale=market_stale)
            if sol_row is not None
            else _unavailable(TokenSection, market_at)
        )
        ecosystem = EcosystemSection(data=_ecosystem(rows), as_of=market_at, stale=market_stale)
        # An empty list is a real answer ("nothing unusual"), not an unavailable section.
        unusual = TokensSection(data=_unusual(rows), as_of=market_at, stale=market_stale)
        if onchain_ok and onchain_at is not None:
            up, down = _movers(rows)
            as_of = min(market_at, onchain_at) if market_at else onchain_at
            stale = market_stale or onchain_stale
            gainers = TokensSection(data=up, as_of=as_of, stale=stale)
            losers = TokensSection(data=down, as_of=as_of, stale=stale)
        else:
            gainers = _unavailable(TokensSection, onchain_at)
            losers = _unavailable(TokensSection, onchain_at)

    trending = await _trending(client)

    # Every sentence comes from this one snapshot of the tracked rows (SOL's change included).
    insights: InsightsSection
    if not market_ok:
        insights = _unavailable(InsightsSection, market_at)
    else:
        insights = InsightsSection(
            data=build_overview_insights(
                rows,
                sol_mint=WSOL_MINT,
                pools=trending.data,
                pools_as_of=trending.as_of,
                stablecoins=stablecoins,
            ),
            as_of=market_at,
            stale=market_stale,
        )

    sections = (sol, ecosystem, gainers, losers, unusual, trending)
    as_ofs = [s.as_of for s in sections if s.as_of is not None]
    return Overview(
        sol=sol,
        ecosystem=ecosystem,
        gainers=gainers,
        losers=losers,
        unusual_volume=unusual,
        trending_pools=trending,
        insights=insights,
        as_of=min(as_ofs) if as_ofs else None,
        stale=any(s.stale for s in sections),
    )
