"""arq jobs. Every job is scheduled-priority, budget-checked first, and never raises upstream
errors (they are logged and the job returns), so a CoinGecko outage cannot crash the worker."""

from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.coingecko import (
    BudgetGuard,
    CoinGeckoClient,
    UpstreamBadRequest,
    UpstreamBudgetExceeded,
    UpstreamUnavailable,
)
from app.config import Settings
from app.models import Token, WatchlistItem
from app.services.alerts import evaluate_alerts as run_alert_evaluation
from app.services.baselines import baselines_empty, refresh_baselines
from app.services.registry import refresh_token_registry, refresh_watch_set
from app.services.stablecoins import refresh_stablecoin_flags
from app.services.tracked import (
    SetName,
    UniverseCapExceeded,
    assert_universe_cap,
    count_tracked,
    refresh_market_rows,
    refresh_onchain_rows,
)

log = structlog.get_logger(__name__)


async def watchlist_source(session: AsyncSession) -> list[tuple[str, int, datetime]]:
    """(mint, watcher_count, last_added_at) per watchlisted mint."""
    rows = await session.execute(
        select(WatchlistItem.mint, func.count(), func.max(WatchlistItem.created_at)).group_by(
            WatchlistItem.mint
        )
    )
    return [(mint, int(count), added) for mint, count, added in rows]


async def _guarded(ctx: dict[str, Any], name: str, work: Callable[[], Awaitable[object]]) -> None:
    budget: BudgetGuard = ctx["budget"]
    if not await budget.allow("scheduled"):
        log.warning("job_skipped_budget", job=name)
        return
    try:
        await work()
    except (UpstreamBudgetExceeded, UpstreamUnavailable, UpstreamBadRequest) as exc:
        log.warning("job_upstream_error", job=name, error=type(exc).__name__, detail=str(exc))
    except UniverseCapExceeded as exc:
        log.error("job_universe_cap", job=name, detail=str(exc))


async def _check_universe(session: AsyncSession, settings: Settings) -> None:
    core, watch = await count_tracked(session)
    assert_universe_cap(core, watch, settings)


async def registry_job(ctx: dict[str, Any]) -> None:
    async def work() -> None:
        async with ctx["sessionmaker"]() as session:
            await refresh_token_registry(session, ctx["client"], ctx["settings"])
            await _check_universe(session, ctx["settings"])
            # After the core set is known: flag its stablecoins (a few category calls a day).
            await refresh_stablecoin_flags(session, ctx["client"])

    await _guarded(ctx, "refresh_token_registry", work)


async def watch_set_job(ctx: dict[str, Any]) -> None:
    async def work() -> None:
        async with ctx["sessionmaker"]() as session:
            watchlisted = await watchlist_source(session)
            await refresh_watch_set(session, watchlisted, ctx["settings"].WATCH_REFRESH_CAP)
            await _check_universe(session, ctx["settings"])

    await _guarded(ctx, "refresh_watch_set", work)


async def _rows(
    ctx: dict[str, Any], name: str, set_name: SetName, *, market: bool, onchain: bool
) -> None:
    async def work() -> None:
        client: CoinGeckoClient = ctx["client"]
        async with ctx["sessionmaker"]() as session:
            await _check_universe(session, ctx["settings"])
            if market:
                await refresh_market_rows(set_name, session, client, ctx["redis"], ctx["settings"])
            if onchain:
                await refresh_onchain_rows(set_name, session, client, ctx["redis"])

    await _guarded(ctx, name, work)


async def refresh_core_market(ctx: dict[str, Any]) -> None:
    await _rows(ctx, "refresh_core_market", "core", market=True, onchain=False)


async def refresh_core_onchain(ctx: dict[str, Any]) -> None:
    await _rows(ctx, "refresh_core_onchain", "core", market=False, onchain=True)


async def refresh_watch_rows(ctx: dict[str, Any]) -> None:
    await _rows(ctx, "refresh_watch_rows", "watch", market=True, onchain=True)


async def tokens_table_empty(session: AsyncSession) -> bool:
    return (await session.execute(select(func.count()).select_from(Token))).scalar_one() == 0


async def refresh_volume_baselines(ctx: dict[str, Any]) -> None:
    """Daily baselines for core + watch tokens (about one call per token)."""

    async def work() -> None:
        async with ctx["sessionmaker"]() as session:
            await refresh_baselines(session, ctx["client"], ctx["redis"])

    await _guarded(ctx, "refresh_volume_baselines", work)


async def volume_baselines_empty(session: AsyncSession) -> bool:
    return await baselines_empty(session)


async def evaluate_alerts(ctx: dict[str, Any]) -> None:
    """Watchlist alerts from stored data only. It makes no upstream calls, so the scheduled
    budget guard does not apply; errors are logged and swallowed like ``_guarded`` does."""
    try:
        async with ctx["sessionmaker"]() as session:
            await run_alert_evaluation(session, ctx["redis"])
    except Exception as exc:
        log.error("job_failed", job="evaluate_alerts", error=type(exc).__name__, detail=str(exc))
