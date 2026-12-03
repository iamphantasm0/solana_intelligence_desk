"""Token detail, chart and pools. Each upstream part degrades independently; a route-level
failure happens only when the whole response depends on a single call."""

import asyncio
import html
import re
from collections.abc import Awaitable, Mapping
from datetime import UTC, datetime
from typing import Any, Literal

import structlog
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.baselines import Baseline
from app.api.errors import NotFound
from app.coingecko import (
    CoinGeckoClient,
    UpstreamBadRequest,
    UpstreamBudgetExceeded,
    UpstreamUnavailable,
)
from app.domain.schemas import (
    BASE_ASSET_MINTS,
    BASE_ASSET_ONCHAIN_NOTICE,
    MarketQuote,
    OnchainStats,
    PoolRow,
    Series,
    TokenDetail,
    TokenLinks,
    TokenMeta,
    _id_tail,
    normalise_candles,
    normalise_market_row,
    normalise_onchain_token,
    normalise_pairs,
    normalise_pool,
    suppress_base_asset_onchain,
)
from app.insights.token import token_context, token_read
from app.models import Token, TokenTracking
from app.services.baselines import baseline_for, load_baselines, ondemand_baseline
from app.services.indicators import DetailParts, compute_indicators, liquidity_summary
from app.services.registry import WSOL_MINT, resolve_mint
from app.services.tracked import load_tokens, read_tracked, tracked_is_stale

log = structlog.get_logger(__name__)

NO_MARKET_NOTICE = "Market-cap data not available from CoinGecko"
NO_ONCHAIN_NOTICE = "On-chain data temporarily unavailable"
DESCRIPTION_MAX = 600
_UPSTREAM_ERRORS = (UpstreamUnavailable, UpstreamBudgetExceeded, UpstreamBadRequest)
_TAG_RE = re.compile(r"<[^>]*>")
_PARA_RE = re.compile(r"(?:\r?\n){2,}|<br\s*/?>\s*<br\s*/?>|</p>", re.IGNORECASE)
_TWITTER_RE = re.compile(r"^[A-Za-z0-9_]{1,15}$")
_TELEGRAM_RE = re.compile(r"^[A-Za-z0-9_]{3,64}$")


async def _attempt[T](coro: Awaitable[T], part: str) -> T | None:
    """Await ``coro``; an upstream failure becomes None (logged without bodies)."""
    try:
        return await coro
    except _UPSTREAM_ERRORS as exc:
        log.warning("token_part_failed", part=part, error=type(exc).__name__)
        return None


def first_paragraph(raw: Any) -> str | None:
    """First paragraph of a CoinGecko description as plain text, at most 600 chars."""
    if not isinstance(raw, str) or not raw.strip():
        return None
    for chunk in _PARA_RE.split(raw):
        text = html.unescape(_TAG_RE.sub("", chunk))
        text = " ".join(text.split())
        if text:
            if len(text) > DESCRIPTION_MAX:
                text = text[: DESCRIPTION_MAX - 1].rstrip() + "…"
            return text
    return None


def _http_url(v: Any) -> str | None:
    if isinstance(v, str) and v.strip().lower().startswith(("http://", "https://")):
        return v.strip()
    return None


def build_links(
    mint: str, coingecko_id: str | None, detail: Mapping[str, Any] | None
) -> TokenLinks:
    links = (detail or {}).get("links") or {}
    homepage = next((u for u in (links.get("homepage") or []) if _http_url(u)), None)
    twitter = links.get("twitter_screen_name")
    telegram = links.get("telegram_channel_identifier")
    return TokenLinks(
        homepage=_http_url(homepage),
        twitter=f"https://x.com/{twitter}"
        if isinstance(twitter, str) and _TWITTER_RE.match(twitter)
        else None,
        telegram=f"https://t.me/{telegram}"
        if isinstance(telegram, str) and _TELEGRAM_RE.match(telegram)
        else None,
        explorer_solscan=f"https://solscan.io/token/{mint}",
        geckoterminal=f"https://www.geckoterminal.com/solana/tokens/{mint}",
        coingecko=f"https://www.coingecko.com/en/coins/{coingecko_id}" if coingecko_id else None,
    )


def _pools_from_included(raw: Mapping[str, Any]) -> dict[str, PoolRow]:
    return {
        str(inc["id"]): normalise_pool(inc)
        for inc in raw.get("included") or []
        if isinstance(inc, dict) and inc.get("type") == "pool" and inc.get("id")
    }


async def _market_quote(
    redis: Redis, client: CoinGeckoClient, token: Token, now: datetime
) -> tuple[MarketQuote, datetime, bool] | None:
    """Tracked row when fresh enough, else one ``coins/markets?ids=`` call."""
    assert token.coingecko_id is not None
    if token.tracking in (TokenTracking.core, TokenTracking.watch):
        set_name: Literal["core", "watch"] = (
            "core" if token.tracking == TokenTracking.core else "watch"
        )
        row = (await read_tracked(redis, set_name, [token], now))[0]
        if (
            row.market is not None
            and row.market_as_of is not None
            and not tracked_is_stale(set_name, "market", row.market_as_of, now)
        ):
            return row.market, row.market_as_of, False
    cached = await client.coins_markets_ids([token.coingecko_id])
    for raw in cached.data or []:
        if isinstance(raw, dict) and raw.get("id") == token.coingecko_id:
            return normalise_market_row(raw), cached.as_of, cached.stale
    return None


async def _onchain(
    client: CoinGeckoClient, mint: str
) -> tuple[OnchainStats, dict[str, Any], datetime, bool] | None:
    cached = await client.onchain_token(mint)
    raw = cached.data or {}
    data = raw.get("data")
    if not isinstance(data, dict) or not data.get("attributes"):
        return None
    stats = normalise_onchain_token(data, _pools_from_included(raw))
    return stats, data, cached.as_of, cached.stale


def top_pool_id(data: Mapping[str, Any]) -> str | None:
    """The token endpoint's first (top) pool address, from its relationships."""
    top = ((data.get("relationships") or {}).get("top_pools") or {}).get("data")
    if isinstance(top, list) and top and isinstance(top[0], dict):
        return _id_tail(top[0].get("id")) or None
    return None


async def _baseline(
    session: AsyncSession,
    client: CoinGeckoClient,
    token: Token,
    top_pool: str | None,
    now: datetime,
) -> Baseline | None:
    """Tracked tokens read the stored baselines; others compute on demand (cached 24h)."""
    listed = bool(token.coingecko_id)
    if token.tracking in (TokenTracking.core, TokenTracking.watch):
        return baseline_for((await load_baselines(session, [token.mint])).get(token.mint), listed)
    if token.mint in BASE_ASSET_MINTS and not listed:
        return None
    return await _attempt(ondemand_baseline(client, token.coingecko_id, top_pool, now), "baseline")


async def get_token_detail(
    redis: Redis,
    session: AsyncSession,
    client: CoinGeckoClient,
    mint: str,
    now: datetime | None = None,
) -> TokenDetail:
    now = now or datetime.now(UTC)
    token = await resolve_mint(session, client, mint)  # ValueError for a bad address
    if token is None:
        raise NotFound(mint)

    async def nothing() -> None:
        return None

    cg_id = token.coingecko_id
    detail_c, market_c, onchain_c, pools_c = await asyncio.gather(
        _attempt(client.coin_detail(cg_id), "coin_detail") if cg_id else nothing(),
        _attempt(_market_quote(redis, client, token, now), "market") if cg_id else nothing(),
        _attempt(_onchain(client, mint), "onchain"),
        # The same cached call as /tokens/{mint}/pools. A base asset's pools are spam-polluted.
        _attempt(client.onchain_token_pools(mint), "pools")
        if mint not in BASE_ASSET_MINTS
        else nothing(),
    )

    detail: Mapping[str, Any] | None = detail_c.data if detail_c is not None else None
    notices: list[str] = []
    as_ofs: list[datetime] = []
    stale = False

    market: MarketQuote | None = None
    if market_c is not None:
        market, m_as_of, m_stale = market_c
        as_ofs.append(m_as_of)
        stale = stale or m_stale
    else:
        notices.append(NO_MARKET_NOTICE)

    onchain: OnchainStats | None = None
    onchain_attrs: Mapping[str, Any] = {}
    onchain_data: Mapping[str, Any] = {}
    if onchain_c is not None:
        onchain, onchain_data, o_as_of, o_stale = onchain_c
        onchain = suppress_base_asset_onchain(mint, onchain)
        if mint in BASE_ASSET_MINTS:
            notices.append(BASE_ASSET_ONCHAIN_NOTICE)
        onchain_attrs = onchain_data.get("attributes") or {}
        as_ofs.append(o_as_of)
        stale = stale or o_stale
    else:
        notices.append(NO_ONCHAIN_NOTICE)
    if detail_c is not None:
        as_ofs.append(detail_c.as_of)
        stale = stale or detail_c.stale

    image = (detail or {}).get("image") or {}
    meta = TokenMeta(
        mint=mint,
        coingecko_id=cg_id,
        symbol=token.symbol,
        name=token.name,
        image_url=token.image_url
        or image.get("large")
        or image.get("small")
        or onchain_attrs.get("image_url")
        or None,
        description=first_paragraph(((detail or {}).get("description") or {}).get("en")),
        categories=[c for c in (detail or {}).get("categories") or [] if isinstance(c, str) and c],
    )
    pools: list[PoolRow] | None = None
    if pools_c is not None:
        pools = [
            normalise_pool(p) for p in (pools_c.data or {}).get("data") or [] if isinstance(p, dict)
        ]
        as_ofs.append(pools_c.as_of)
        stale = stale or pools_c.stale
    top_pool = top_pool_id(onchain_data) if onchain_c is not None else None
    if top_pool is None and pools:
        top_pool = max(pools, key=lambda p: p.reserve_usd or 0.0).address
    indicators = compute_indicators(
        token,
        DetailParts(market=market, onchain=onchain, top_pool_address=top_pool),
        pools,
        await _baseline(session, client, token, top_pool, now),
        now,
    )
    base_asset = mint in BASE_ASSET_MINTS
    # One pool set (the pools list) feeds this summary and the on-chain indicators.
    liquidity = None if base_asset else liquidity_summary(pools)
    # SOL's changes and the rank population: the same tracked snapshot as the overview.
    core_rows = await read_tracked(redis, "core", await load_tokens(session, "core"), now)
    context = token_context(
        mint=mint,
        market=market,
        onchain=onchain,
        liquidity=liquidity,
        pools=pools,
        core_rows=core_rows,
        sol_mint=WSOL_MINT,
        base_asset=base_asset,
    )
    read = token_read(
        symbol=token.symbol,
        market=market,
        indicators=indicators,
        liquidity=liquidity,
        context=context,
    )
    return TokenDetail(
        meta=meta,
        market=market,
        onchain=onchain,
        indicators=indicators,
        liquidity=liquidity,
        links=build_links(mint, cg_id, detail),
        notices=notices,
        read=read,
        context=context,
        as_of=min(as_ofs) if as_ofs else now,
        stale=stale,
    )


async def _top_pool_address(client: CoinGeckoClient, mint: str) -> str | None:
    cached = await client.onchain_token(mint)
    addr = top_pool_id((cached.data or {}).get("data") or {})
    if addr:
        return addr
    pools = await client.onchain_token_pools(mint)
    for item in (pools.data or {}).get("data") or []:
        if isinstance(item, dict):
            row = normalise_pool(item)
            if row.address:
                return row.address
    return None


async def get_token_chart(
    session: AsyncSession,
    client: CoinGeckoClient,
    mint: str,
    days: Literal[1, 7, 30, 90, 365],
) -> Series:
    token = await resolve_mint(session, client, mint)
    if token is None:
        raise NotFound(mint)
    if token.coingecko_id:
        cached = await client.market_chart(token.coingecko_id, days)
        raw = cached.data or {}
        return Series(
            prices=normalise_pairs(raw.get("prices")),
            volumes=normalise_pairs(raw.get("total_volumes")),
            market_caps=normalise_pairs(raw.get("market_caps")),
            source="coingecko_market_chart",
            as_of=cached.as_of,
            stale=cached.stale,
        )
    pool = await _top_pool_address(client, mint)
    if pool is None:
        return Series(prices=[], volumes=[], source="onchain_pool_ohlcv")
    ohlcv = await (client.pool_ohlcv_hour(pool) if days <= 4 else client.pool_ohlcv_day(pool))
    candles = (((ohlcv.data or {}).get("data") or {}).get("attributes") or {}).get("ohlcv_list")
    prices, volumes = normalise_candles(candles, days)
    return Series(
        prices=prices,
        volumes=volumes,
        market_caps=None,
        source="onchain_pool_ohlcv",
        as_of=ohlcv.as_of,
        stale=ohlcv.stale,
    )


async def fetch_token_pools(
    session: AsyncSession, client: CoinGeckoClient, mint: str
) -> tuple[list[PoolRow], datetime | None]:
    """The token's pools sorted by reserve, and when that data was fetched. A base asset's
    pools are spam-polluted, so they are empty."""
    if mint in BASE_ASSET_MINTS:
        return [], None
    token = await resolve_mint(session, client, mint)
    if token is None:
        raise NotFound(mint)
    cached = await client.onchain_token_pools(mint)
    pools = [
        normalise_pool(p) for p in (cached.data or {}).get("data") or [] if isinstance(p, dict)
    ]
    pools.sort(key=lambda p: -1.0 if p.reserve_usd is None else p.reserve_usd, reverse=True)
    return pools, cached.as_of


async def get_token_pools(
    session: AsyncSession, client: CoinGeckoClient, mint: str
) -> list[PoolRow]:
    return (await fetch_token_pools(session, client, mint))[0]
