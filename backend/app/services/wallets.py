"""The wallets section of a token page: recent traders, CoinGecko's top traders and the
largest holders. Each upstream part degrades on its own; the route answers 200 with
``unavailable[part]`` for any part that failed.

Fetched trades are stored (the by-product history), and each fresh trades fetch writes one
``token.wallet_concentration`` observation.
"""

from datetime import UTC, datetime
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
from app.domain.schemas import TokenWallets, TraderRow, to_float, to_int
from app.insights.wallets import wallet_read
from app.intelligence.observations import record_observation
from app.intelligence.trades import SOURCE, TradeEvent, normalise_token_trades, persist_trades
from app.intelligence.wallet_activity import (
    SOLANA_EXPLORER,
    concentration_evidence,
    holder_concentration,
    summarise_traders,
)
from app.models.observation import Observation
from app.services.registry import resolve_mint

log = structlog.get_logger(__name__)

CONCENTRATION_KIND = "token.wallet_concentration"
NOT_SUPPORTED = "not_supported_for_token"
DATA_UNAVAILABLE = "data_unavailable"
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
    seen = await session.scalar(
        select(Observation.id)
        .where(
            Observation.subject_type == "token",
            Observation.subject_id == mint,
            Observation.kind == CONCENTRATION_KIND,
            Observation.observed_at >= fetched_at,
        )
        .limit(1)
    )
    if seen is not None:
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


async def _store(
    session: AsyncSession, mint: str, events: list[TradeEvent], share: float | None, at: datetime
) -> None:
    """Best effort: a storage failure never fails the page."""
    try:
        async with session.begin_nested():
            await persist_trades(session, events)
            if share is not None:
                await _record_concentration(session, mint, events, share, at)
        await session.commit()
    except SQLAlchemyError as exc:
        log.warning("wallet_store_failed", error=type(exc).__name__)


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
