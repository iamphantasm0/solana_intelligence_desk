"""Token discovery over the tracked core rows (no upstream calls)."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Literal

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.schemas import Page, TokenRow
from app.services.tracked import load_tokens, read_tracked, tracked_age, tracked_is_stale

# volume_vs_median and dex_vol_liq arrive with the indicators in Phase 3.
SortKey = Literal["market_cap", "volume_24h", "change_24h"]
Order = Literal["asc", "desc"]
MAX_PER_PAGE = 100

_KEYS: dict[str, Callable[[TokenRow], float | None]] = {
    "market_cap": lambda r: r.market.market_cap_usd if r.market else None,
    "volume_24h": lambda r: r.market.volume_24h_usd if r.market else None,
    "change_24h": lambda r: r.market.change_24h_pct if r.market else None,
}


async def list_tokens(
    redis: Redis,
    session: AsyncSession,
    sort: SortKey,
    order: Order,
    page: int,
    per_page: int,
    now: datetime | None = None,
) -> Page[TokenRow]:
    if page < 1 or not 1 <= per_page <= MAX_PER_PAGE:
        raise ValueError("page must be >= 1 and per_page within 1..100")
    tokens = await load_tokens(session, "core")
    rows = await read_tracked(redis, "core", tokens, now)
    key = _KEYS[sort]
    present = [r for r in rows if key(r) is not None]
    missing = [r for r in rows if key(r) is None]  # nulls last, in rank order, both directions
    present.sort(key=lambda r: key(r) or 0.0, reverse=order == "desc")
    ordered = present + missing
    start = (page - 1) * per_page
    now = now or datetime.now(UTC)
    market_at = (await tracked_age(redis, "core"))["market"]
    return Page[TokenRow](
        items=ordered[start : start + per_page],
        page=page,
        per_page=per_page,
        total=len(ordered),
        as_of=market_at,
        stale=market_at is not None and tracked_is_stale("core", "market", market_at, now),
    )
