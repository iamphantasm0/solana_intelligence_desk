"""The wallets section of a token page: recent traders, CoinGecko's top traders and the
largest holders. Each upstream part degrades on its own; the route answers 200 with
``unavailable[part]`` for any part that failed.

Fetched trades are stored (the by-product history), and each fresh trades fetch writes one
``token.wallet_concentration`` observation.
"""

import statistics
from collections import defaultdict
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import structlog
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import NotFound
from app.coingecko import (
    CoinGeckoClient,
    UpstreamBadRequest,
    UpstreamBudgetExceeded,
    UpstreamUnavailable,
)
from app.domain.schemas import (
    TokenWallets,
    TraderRow,
    WalletActivity,
    WalletCoverage,
    WalletPnl,
    WalletPnlToken,
    WalletProfile,
    WalletTag,
    WalletTokenFlow,
    WalletTrade,
    normalise_pool,
    to_float,
    to_int,
)
from app.insights import rules
from app.insights.wallet_profile import profile_read
from app.insights.wallets import wallet_read
from app.intelligence.co_traders import co_trader_rows
from app.intelligence.observations import has_observation_since, record_observation
from app.intelligence.tags import Tag, classify_wallet
from app.intelligence.trades import (
    SOURCE,
    TradeEvent,
    normalise_token_trades,
    normalise_wallet_trades,
    persist_trades,
)
from app.intelligence.wallet_activity import (
    SOLANA_EXPLORER,
    concentration_evidence,
    holder_concentration,
    summarise_traders,
)
from app.models.token import Token
from app.services.registry import resolve_mint

log = structlog.get_logger(__name__)

CONCENTRATION_KIND = "token.wallet_concentration"
NOT_SUPPORTED = "not_supported_for_token"
DATA_UNAVAILABLE = "data_unavailable"
IMPLAUSIBLE_VALUES = "implausible_values"
# top_traders is refused (not an outage) for SOL, stablecoins and tokens older than Sep 2023.
_REFUSED_STATUSES = (400, 404, 422)
_UPSTREAM_ERRORS = (UpstreamUnavailable, UpstreamBudgetExceeded, UpstreamBadRequest)


def _trader_rows(raw: Any) -> list[TraderRow]:
    attrs = ((raw or {}).get("data") or {}).get("attributes") or {}
    rows: list[TraderRow] = []
    for t in attrs.get("traders") or []:
        if not isinstance(t, dict) or not isinstance(t.get("address"), str):
            continue
        label = t.get("label")
        rows.append(
            TraderRow(
                address=t["address"],
                label=label.strip() if isinstance(label, str) and label.strip() else None,
                realized_pnl_usd=to_float(t.get("realized_pnl_usd")),
                unrealized_pnl_usd=to_float(t.get("unrealized_pnl_usd")),
                buys=to_int(t.get("total_buy_count")),
                sells=to_int(t.get("total_sell_count")),
                buy_usd=to_float(t.get("total_buy_usd")),
                sell_usd=to_float(t.get("total_sell_usd")),
                explorer_url=f"{SOLANA_EXPLORER}{t['address']}",
            )
        )
    return rows


async def _record_concentration(
    session: AsyncSession, mint: str, events: list[TradeEvent], share: float, fetched_at: datetime
) -> None:
    """One observation per trades fetch: skipped when one was already written for this data."""
    if await has_observation_since(
        session, subject_type="token", subject_id=mint, kind=CONCENTRATION_KIND, since=fetched_at
    ):
        return
    await record_observation(
        session,
        subject_type="token",
        subject_id=mint,
        kind=CONCENTRATION_KIND,
        value=Decimal(str(share)),
        window=f"latest_{len(events)}_trades",
        source=SOURCE,
        evidence=concentration_evidence(events),
    )


async def _best_effort(session: AsyncSession, work: Callable[[], Awaitable[None]]) -> None:
    """Run storage in a savepoint and commit. A storage failure is logged, never raised: it
    must not fail the page."""
    try:
        async with session.begin_nested():
            await work()
        await session.commit()
    except SQLAlchemyError as exc:
        log.warning("wallet_store_failed", error=type(exc).__name__)


async def _store(
    session: AsyncSession, mint: str, events: list[TradeEvent], share: float | None, at: datetime
) -> None:
    async def work() -> None:
        await persist_trades(session, events)
        if share is not None:
            await _record_concentration(session, mint, events, share, at)

    await _best_effort(session, work)


async def get_token_wallets(
    session: AsyncSession, client: CoinGeckoClient, mint: str
) -> TokenWallets:
    token = await resolve_mint(session, client, mint)  # ValueError for a bad address
    if token is None:
        raise NotFound(mint)

    unavailable: dict[str, str] = {}
    as_ofs: list[datetime] = []
    stale = False

    activity = None
    events: list[TradeEvent] = []
    try:
        trades = await client.onchain_token_trades(mint)
    except _UPSTREAM_ERRORS as exc:
        log.warning("wallet_part_failed", part="activity", error=type(exc).__name__)
        unavailable["activity"] = DATA_UNAVAILABLE
    else:
        events = normalise_token_trades(trades.data or {}, mint)
        activity = summarise_traders(events)
        as_ofs.append(trades.as_of)
        stale = stale or trades.stale
        await _store(session, mint, events, activity.top5_buy_share, trades.as_of)

    top_traders: list[TraderRow] = []
    try:
        traders = await client.token_top_traders(mint)
    except UpstreamBadRequest as exc:
        log.warning("wallet_part_failed", part="top_traders", status=exc.status)
        unavailable["top_traders"] = (
            NOT_SUPPORTED if exc.status in _REFUSED_STATUSES else DATA_UNAVAILABLE
        )
    except (UpstreamUnavailable, UpstreamBudgetExceeded) as exc:
        log.warning("wallet_part_failed", part="top_traders", error=type(exc).__name__)
        unavailable["top_traders"] = DATA_UNAVAILABLE
    else:
        top_traders = _trader_rows(traders.data)
        as_ofs.append(traders.as_of)
        stale = stale or traders.stale

    holders = None
    try:
        held = await client.token_top_holders(mint)
    except _UPSTREAM_ERRORS as exc:
        log.warning("wallet_part_failed", part="holders", error=type(exc).__name__)
        unavailable["holders"] = DATA_UNAVAILABLE
    else:
        holders = holder_concentration(held.data)
        as_ofs.append(held.as_of)
        stale = stale or held.stale

    return TokenWallets(
        activity=activity,
        top_traders=top_traders,
        holders=holders,
        read=wallet_read(activity, holders),
        unavailable=unavailable,
        as_of=min(as_ofs) if as_ofs else datetime.now(UTC),
        stale=stale,
    )


# -- the wallet profile page ------------------------------------------------------------------

TAG_KIND_PREFIX = "wallet.tag."
RECENT_TRADES_MAX = 25
TOKEN_ROWS_MAX = 10
PEEK_MINTS_MAX = 20  # cached pool lookups for early_entrant: at most this many mints


def _ordered(events: list[TradeEvent]) -> list[TradeEvent]:
    return sorted(events, key=lambda t: (t.block_time, t.tx_hash, t.id), reverse=True)


async def _symbols(session: AsyncSession, mints: set[str]) -> dict[str, str]:
    if not mints:
        return {}
    rows = await session.execute(select(Token.mint, Token.symbol).where(Token.mint.in_(mints)))
    return {mint: symbol for mint, symbol in rows.all()}


async def _pool_created(client: CoinGeckoClient, mints: list[str]) -> dict[str, datetime]:
    """Creation time of each mint's largest pool, from pools already in the cache. Mints whose
    pools are not cached are left out (no early_entrant tag for them). No upstream calls."""
    out: dict[str, datetime] = {}
    for mint in mints[:PEEK_MINTS_MAX]:
        raw = await client.peek_onchain_token_pools(mint)
        pools = [normalise_pool(p) for p in (raw or {}).get("data") or [] if isinstance(p, dict)]
        pools = [p for p in pools if p.created_at is not None]
        if pools:
            top = max(pools, key=lambda p: p.reserve_usd if p.reserve_usd is not None else -1.0)
            assert top.created_at is not None
            out[mint] = top.created_at
    return out


def _activity(window: list[TradeEvent]) -> WalletActivity:
    buys = sum((t.volume_usd for t in window if t.kind == "buy"), Decimal(0))
    sells = sum((t.volume_usd for t in window if t.kind == "sell"), Decimal(0))
    times = [t.block_time for t in window]
    return WalletActivity(
        trades_7d=len(window),
        tokens_7d=len({t.mint for t in window}),
        pools_7d=len({t.pool_address for t in window if t.pool_address}),
        first_seen_window=min(times) if times else None,
        last_trade_at=max(times) if times else None,
        buy_usd_7d=float(buys),
        sell_usd_7d=float(sells),
        net_usd_7d=float(buys - sells),
        median_trade_usd=float(statistics.median(t.volume_usd for t in window)) if window else None,
    )


def _token_flows(window: list[TradeEvent], symbols: dict[str, str]) -> list[WalletTokenFlow]:
    by_mint: dict[str, list[TradeEvent]] = defaultdict(list)
    for t in window:
        by_mint[t.mint].append(t)
    flows = []
    for mint, group in by_mint.items():
        buy = sum((t.volume_usd for t in group if t.kind == "buy"), Decimal(0))
        sell = sum((t.volume_usd for t in group if t.kind == "sell"), Decimal(0))
        flows.append(
            WalletTokenFlow(
                mint=mint,
                symbol=symbols.get(mint),
                trades=len(group),
                buy_usd=float(buy),
                sell_usd=float(sell),
                net_usd=float(buy - sell),
            )
        )
    flows.sort(key=lambda f: (-(f.buy_usd + f.sell_usd), f.mint))
    return flows[:TOKEN_ROWS_MAX]


def _implausible(value: float | None) -> bool:
    return value is not None and abs(Decimal(str(value))) > rules.PNL_PLAUSIBLE_MAX_USD


def _pnl(raw: Any, wanted: list[str]) -> WalletPnl | None:
    """CoinGecko's totals as given, plus its stats for the mints in ``wanted``.

    None when a total exceeds ``PNL_PLAUSIBLE_MAX_USD`` (program or pooled addresses); a token
    whose own figures exceed it is dropped.
    """
    attrs = ((raw or {}).get("data") or {}).get("attributes") or {}
    stats: dict[str, WalletPnlToken] = {}
    for s in attrs.get("token_stats") or []:
        if not isinstance(s, dict) or s.get("network") not in (None, "solana"):
            continue
        addr = s.get("address")
        if isinstance(addr, str) and addr in wanted:
            token = WalletPnlToken(
                mint=addr,
                symbol=s.get("symbol"),
                name=s.get("name"),
                realized_pnl_usd=to_float(s.get("realized_pnl_usd")),
                unrealized_pnl_usd=to_float(s.get("unrealized_pnl_usd")),
                buys=to_int(s.get("total_buy_count")),
                sells=to_int(s.get("total_sell_count")),
                buy_usd=to_float(s.get("total_buy_usd")),
                sell_usd=to_float(s.get("total_sell_usd")),
            )
            if not (_implausible(token.realized_pnl_usd) or _implausible(token.unrealized_pnl_usd)):
                stats[addr] = token
    realized = to_float(attrs.get("total_realized_pnl_usd"))
    unrealized = to_float(attrs.get("total_unrealized_pnl_usd"))
    if _implausible(realized) or _implausible(unrealized):
        return None
    return WalletPnl(
        total_realized_usd=realized,
        total_unrealized_usd=unrealized,
        tokens=[stats[m] for m in wanted if m in stats],
    )


def _coverage(seen: int, truncated: bool, window: list[TradeEvent]) -> WalletCoverage:
    if truncated:
        first = min((t.block_time for t in window), default=None)
        since = f" (back to {first:%Y-%m-%d %H:%M} UTC)" if first else ""
        note = (
            "CoinGecko returns at most 100 trades per wallet, so this history is truncated to "
            f"the latest 100 trades{since}. Older trades in the 7-day window are not shown and "
            "are not counted in the figures or tags."
        )
    elif seen == 0:
        note = (
            "CoinGecko returned no trades by this wallet for the last 7 days. The wallet may "
            "be inactive, or CoinGecko may not cover its venues."
        )
    else:
        note = (
            "Trades are the last 7 days of this wallet's swaps that CoinGecko covers. Trades "
            "on other venues or earlier than 7 days are not included."
        )
    return WalletCoverage(trades_seen=seen, truncated=truncated, note=note)


async def _store_wallet(
    session: AsyncSession, address: str, events: list[TradeEvent], tags: list[Tag], at: datetime
) -> None:
    """Store the trades and one ``wallet.tag.<name>`` observation per tag. Observations are
    skipped for a tag name already observed from data this fresh (checked before writing, so
    two tokens' accumulator tags in one profile both land)."""

    async def work() -> None:
        await persist_trades(session, events)
        fresh = {
            name
            for name in {t.tag for t in tags}
            if not await has_observation_since(
                session,
                subject_type="wallet",
                subject_id=address,
                kind=TAG_KIND_PREFIX + name,
                since=at,
            )
        }
        for tag in tags:
            if tag.tag not in fresh:
                continue
            await record_observation(
                session,
                subject_type="wallet",
                subject_id=address,
                kind=TAG_KIND_PREFIX + tag.tag,
                value=Decimal(tag.evidence_count),
                window=tag.window,
                source=SOURCE,
                evidence={
                    "subject_mint": tag.subject_mint,
                    "evidence_count": tag.evidence_count,
                    "tx_hashes": tag.evidence,
                },
            )

    await _best_effort(session, work)


async def get_wallet_profile(
    session: AsyncSession, client: CoinGeckoClient, address: str
) -> WalletProfile:
    """Trades are essential (their failure propagates as the usual upstream error); PnL is a
    separate part that degrades into ``unavailable``."""
    trades = await client.wallet_trades(address)
    raw_rows = [r for r in (trades.data or {}).get("data") or [] if isinstance(r, dict)]
    truncated = len(raw_rows) >= rules.WALLET_TRADES_PAGE
    events = normalise_wallet_trades(trades.data or {}, address)

    now = datetime.now(UTC)
    window = _ordered(
        [t for t in events if now - timedelta(days=rules.TAG_WINDOW_DAYS) <= t.block_time <= now]
    )
    by_count: dict[str, int] = defaultdict(int)
    for t in window:
        by_count[t.mint] += 1
    mints_by_activity = sorted(by_count, key=lambda m: (-by_count[m], m))
    pool_created = await _pool_created(client, mints_by_activity)
    raw_tags = classify_wallet(events, now=now, pool_created=pool_created)
    symbols = await _symbols(session, set(by_count))

    unavailable: dict[str, str] = {}
    as_ofs = [trades.as_of]
    stale = trades.stale
    flows = _token_flows(window, symbols)
    pnl: WalletPnl | None = None
    try:
        cg_pnl = await client.wallet_pnl(address)
    except _UPSTREAM_ERRORS as exc:
        log.warning("wallet_part_failed", part="pnl", error=type(exc).__name__)
        unavailable["pnl"] = DATA_UNAVAILABLE
    else:
        pnl = _pnl(cg_pnl.data, [f.mint for f in flows])
        if pnl is None:
            log.warning("wallet_pnl_implausible")
            unavailable["pnl"] = IMPLAUSIBLE_VALUES
        as_ofs.append(cg_pnl.as_of)
        stale = stale or cg_pnl.stale

    await _store_wallet(session, address, events, raw_tags, trades.as_of)

    co_traders = []
    try:
        async with session.begin_nested():
            co_traders = await co_trader_rows(session, address)
    except SQLAlchemyError as exc:
        log.warning("wallet_part_failed", part="co_trading", error=type(exc).__name__)
        unavailable["co_trading"] = DATA_UNAVAILABLE

    tags = [
        WalletTag(
            tag=t.tag,
            window=t.window,
            evidence_count=t.evidence_count,
            evidence=t.evidence,
            subject_mint=t.subject_mint,
            subject_symbol=symbols.get(t.subject_mint) if t.subject_mint else None,
        )
        for t in raw_tags
    ]
    activity = _activity(window)
    return WalletProfile(
        address=address,
        explorer_url=f"{SOLANA_EXPLORER}{address}",
        activity=activity,
        tags=tags,
        token_activity=flows,
        pnl=pnl,
        recent_trades=[
            WalletTrade(
                tx_hash=t.tx_hash,
                mint=t.mint,
                symbol=symbols.get(t.mint),
                kind=t.kind,
                volume_usd=float(t.volume_usd),
                block_time=t.block_time,
                pool_address=t.pool_address,
                explorer_url=f"https://solscan.io/tx/{t.tx_hash}",
            )
            for t in window[:RECENT_TRADES_MAX]
        ],
        coverage=_coverage(len(window), truncated, window),
        co_traders=co_traders,
        read=profile_read(activity, tags, truncated=truncated),
        unavailable=unavailable,
        as_of=min(as_ofs),
        stale=stale,
    )
