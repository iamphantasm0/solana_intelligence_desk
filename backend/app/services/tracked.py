"""Capped tracked sets. Market and on-chain parts are stored separately in Redis because their
refresh cadences (and max stale ages) differ:

    tracked:{set}:market  = {"built_at": iso, "items": {mint: MarketQuote}}
    tracked:{set}:onchain = {"built_at": iso, "items": {mint: OnchainStats}}
"""

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal

import structlog
from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.coingecko import (
    MULTI_MAX_ADDRESSES,
    POLICIES,
    CoinGeckoClient,
)
from app.coingecko.client import MARKETS_IDS_MAX
from app.config import Settings, get_settings
from app.domain.schemas import (
    BASE_ASSET_MINTS,
    MarketQuote,
    OnchainStats,
    TokenRow,
    normalise_market_row,
    normalise_multi,
    suppress_base_asset_onchain,
)
from app.models import LiquiditySnapshot, Token, TokenTracking

log = structlog.get_logger(__name__)

SetName = Literal["core", "watch"]
# Keep a part in Redis long enough for /health/upstream to report its age even when it is
# already too old to serve.
KEY_TTL_S = 24 * 3600

MARKET_POLICY: dict[str, str] = {"core": "coins_markets_category", "watch": "coins_markets_ids"}
ONCHAIN_POLICY: dict[str, str] = {
    "core": "onchain_tokens_multi",
    "watch": "onchain_tokens_multi_watch",
}


class UniverseCapExceeded(RuntimeError):
    pass


def assert_universe_cap(
    core_count: int, watch_count: int, settings: Settings | None = None
) -> None:
    """The scheduled universe is hard-capped at CORE_SET_SIZE + WATCH_REFRESH_CAP
    (110 by default)."""
    s = settings or get_settings()
    cap = s.CORE_SET_SIZE + s.WATCH_REFRESH_CAP
    if core_count + watch_count > cap:
        raise UniverseCapExceeded(
            f"scheduled universe {core_count}+{watch_count} exceeds cap {cap}"
        )


def _key(set_name: str, part: str) -> str:
    return f"tracked:{set_name}:{part}"


def _utcnow() -> datetime:
    return datetime.now(UTC)


async def load_tokens(session: AsyncSession, set_name: SetName) -> list[Token]:
    """Tokens of a tracked set, best rank first."""
    stmt = (
        select(Token)
        .where(Token.tracking == TokenTracking(set_name))
        .order_by(Token.market_cap_rank.asc().nulls_last(), Token.mint)
    )
    return list((await session.execute(stmt)).scalars().all())


async def is_tracked(session: AsyncSession, mint: str) -> bool:
    """Whether ``mint`` is in the core or watch set. One primary-key lookup; the row stays in
    the session's identity map, so the route's later ``resolve_mint`` reuses it without a query."""
    token = await session.get(Token, mint)
    return token is not None and token.tracking in (TokenTracking.core, TokenTracking.watch)


async def count_tracked(session: AsyncSession) -> tuple[int, int]:
    rows = (
        await session.execute(
            select(Token.tracking, func.count())
            .where(Token.tracking.in_([TokenTracking.core, TokenTracking.watch]))
            .group_by(Token.tracking)
        )
    ).all()
    counts = {t: n for t, n in rows}
    return counts.get(TokenTracking.core, 0), counts.get(TokenTracking.watch, 0)


async def _write(
    redis: Redis, set_name: str, part: str, built_at: datetime, items: dict[str, Any]
) -> None:
    payload = json.dumps({"built_at": built_at.isoformat(), "items": items})
    await redis.set(_key(set_name, part), payload, ex=KEY_TTL_S)


async def build_market_items(
    set_name: SetName,
    client: CoinGeckoClient,
    id_to_mint: dict[str, str],
    settings: Settings,
) -> tuple[datetime, dict[str, dict[str, Any]]]:
    """Fetch market rows for a set. Core: one category call. Watch: ``coins_markets_ids`` in
    chunks of <= 50 ids. Returns (oldest as_of of the data used, {mint: MarketQuote dict})."""
    if set_name == "core":
        responses = [
            await client.coins_markets_category(
                per_page=settings.CORE_SET_SIZE, priority="scheduled", force=True
            )
        ]
    else:
        ids = list(id_to_mint)
        responses = [
            await client.coins_markets_ids(
                ids[i : i + MARKETS_IDS_MAX], priority="scheduled", force=True
            )
            for i in range(0, len(ids), MARKETS_IDS_MAX)
        ]
    built_at = _utcnow()
    items: dict[str, dict[str, Any]] = {}
    for res in responses:
        built_at = min(built_at, res.as_of)
        for raw in res.data:
            mint = id_to_mint.get(str(raw.get("id")))
            if mint is not None:
                items[mint] = normalise_market_row(raw).model_dump()
    return built_at, items


async def build_onchain_items(
    set_name: SetName, client: CoinGeckoClient, mints: Sequence[str]
) -> tuple[datetime, dict[str, dict[str, Any]]]:
    """``tokens/multi`` in batches of ``MULTI_MAX_ADDRESSES``. Mints the upstream omits are
    simply absent from the result."""
    built_at = _utcnow()
    items: dict[str, dict[str, Any]] = {}
    for i in range(0, len(mints), MULTI_MAX_ADDRESSES):
        batch = list(mints[i : i + MULTI_MAX_ADDRESSES])
        res = await client.onchain_tokens_multi(
            batch, watch=set_name == "watch", priority="scheduled", force=True
        )
        built_at = min(built_at, res.as_of)
        wanted = set(batch)
        for mint, stats in normalise_multi(res.data).items():
            if mint in wanted:
                items[mint] = stats.model_dump()
    return built_at, items


async def refresh_market_rows(
    set_name: SetName,
    session: AsyncSession,
    client: CoinGeckoClient,
    redis: Redis,
    settings: Settings,
) -> int:
    """Refresh ``tracked:{set}:market``. Returns the number of tokens with a market row."""
    tokens = await load_tokens(session, set_name)
    id_to_mint = {t.coingecko_id: t.mint for t in tokens if t.coingecko_id}
    built_at, items = await build_market_items(set_name, client, id_to_mint, settings)
    await _write(redis, set_name, "market", built_at, items)
    log.info("tracked_market_refreshed", set=set_name, tokens=len(tokens), rows=len(items))
    return len(items)


async def _write_liquidity_snapshots(
    session: AsyncSession, captured_at: datetime, items: dict[str, dict[str, Any]]
) -> None:
    """Store the liquidity this refresh already fetched (no upstream call). A token needs both
    total and top-pool reserves, and the base asset is excluded (its reserves are not
    meaningful). A repeat of the same ``captured_at`` is ignored."""
    values = []
    for mint, stats in items.items():
        pool = stats.get("top_pool") or {}
        reserve, top = stats.get("liquidity_usd"), pool.get("reserve_usd")
        if mint in BASE_ASSET_MINTS or reserve is None or top is None:
            continue
        values.append(
            {
                "mint": mint,
                "captured_at": captured_at,
                "reserve_usd": Decimal(str(reserve)),
                "top_pool_reserve_usd": Decimal(str(top)),
            }
        )
    if not values:
        return
    await session.execute(pg_insert(LiquiditySnapshot).values(values).on_conflict_do_nothing())
    await session.commit()


async def refresh_onchain_rows(
    set_name: SetName,
    session: AsyncSession,
    client: CoinGeckoClient,
    redis: Redis,
) -> int:
    """Refresh ``tracked:{set}:onchain``. Returns the number of tokens with on-chain data."""
    tokens = await load_tokens(session, set_name)
    built_at, items = await build_onchain_items(set_name, client, [t.mint for t in tokens])
    await _write(redis, set_name, "onchain", built_at, items)
    await _write_liquidity_snapshots(session, built_at, items)
    log.info("tracked_onchain_refreshed", set=set_name, tokens=len(tokens), rows=len(items))
    return len(items)


async def _read_part(
    redis: Redis, set_name: str, part: str
) -> tuple[datetime, dict[str, Any]] | None:
    raw = await redis.get(_key(set_name, part))
    if raw is None:
        return None
    try:
        obj = json.loads(raw)
        built_at = datetime.fromisoformat(obj["built_at"])
        items = obj["items"]
        if built_at.tzinfo is None:
            built_at = built_at.replace(tzinfo=UTC)
        return built_at, dict(items)
    except (ValueError, KeyError, TypeError):
        return None


async def read_top_pools(redis: Redis, set_name: SetName) -> dict[str, str]:
    """{mint: top pool address} from the stored on-chain part (no freshness check: the
    baseline job only pins a pool, it does not display values)."""
    read = await _read_part(redis, set_name, "onchain")
    out: dict[str, str] = {}
    for mint, stats in (read[1] if read else {}).items():
        pool = (stats or {}).get("top_pool") or {}
        if isinstance(pool.get("address"), str) and pool["address"]:
            out[mint] = pool["address"]
    return out


async def tracked_age(redis: Redis, set_name: SetName) -> dict[str, datetime | None]:
    """``built_at`` of each stored part (None when never built or evicted)."""
    out: dict[str, datetime | None] = {}
    for part in ("market", "onchain"):
        read = await _read_part(redis, set_name, part)
        out[part] = read[0] if read else None
    return out


def tracked_is_stale(set_name: SetName, part: str, built_at: datetime, now: datetime) -> bool:
    """A stored part counts as served-stale once it is older than two fresh TTLs, i.e. at least
    one scheduled refresh was missed (the worker refreshes about once per fresh TTL)."""
    policy = POLICIES[(MARKET_POLICY if part == "market" else ONCHAIN_POLICY)[set_name]]
    return (now - built_at).total_seconds() > 2 * policy.fresh_ttl


async def read_tracked(
    redis: Redis,
    set_name: SetName,
    tokens: Sequence[Token],
    now: datetime | None = None,
) -> list[TokenRow]:
    """Merge token metadata with both stored parts. A part older than its endpoint's max
    stale age is dropped (its field and ``*_as_of`` become None) rather than served."""
    now = now or _utcnow()
    market = await _read_part(redis, set_name, "market")
    onchain = await _read_part(redis, set_name, "onchain")

    def fresh(part: tuple[datetime, dict[str, Any]] | None, policy: str) -> dict[str, Any] | None:
        if part is None:
            return None
        if (now - part[0]).total_seconds() > POLICIES[policy].max_stale:
            return None
        return part[1]

    market_items = fresh(market, MARKET_POLICY[set_name])
    onchain_items = fresh(onchain, ONCHAIN_POLICY[set_name])
    rows: list[TokenRow] = []
    for t in tokens:
        m = market_items.get(t.mint) if market_items is not None else None
        o = onchain_items.get(t.mint) if onchain_items is not None else None
        rows.append(
            TokenRow(
                mint=t.mint,
                coingecko_id=t.coingecko_id,
                symbol=t.symbol,
                name=t.name,
                image_url=t.image_url,
                market=MarketQuote.model_validate(m) if m is not None else None,
                onchain=suppress_base_asset_onchain(
                    t.mint, OnchainStats.model_validate(o) if o is not None else None
                ),
                market_as_of=market[0] if m is not None and market else None,
                onchain_as_of=onchain[0] if o is not None and onchain else None,
                is_stablecoin=t.is_stablecoin,
                is_yield_stable=t.is_yield_stable,
                is_stable_value=t.is_stable_value,
            )
        )
    return rows
