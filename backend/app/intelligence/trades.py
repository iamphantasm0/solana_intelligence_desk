"""Normalise CoinGecko trade records into `TradeEvent`s and persist them idempotently."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Literal

import structlog
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.trade_event import TradeEvent as TradeEventRow

log = structlog.get_logger()

SOURCE = "coingecko"


@dataclass(frozen=True)
class TradeEvent:
    # The same swap can arrive from token-trades and wallet-trades with the same `id`;
    # persist_trades keeps the first row seen (ON CONFLICT DO NOTHING).
    # Both paths derive the same mint.
    id: str
    mint: str
    pool_address: str | None
    wallet: str
    kind: Literal["buy", "sell"]
    token_amount: Decimal
    volume_usd: Decimal
    block_time: datetime
    tx_hash: str
    source: str


def _parse_time(value: str) -> datetime:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _to_event(item: dict[str, Any], mint: str | None) -> TradeEvent | None:
    """One CoinGecko trade, or None for anomalous or malformed records.

    Without a mint (wallet trades) `kind` is relative to the traded token: a buy receives
    `to_token`, a sell gives `from_token`.
    """
    a = item.get("attributes") or {}
    if a.get("is_anomalous") is True:
        return None
    kind = a.get("kind")
    if mint is not None:
        # The record's `kind` is relative to one side of the pair; derive ours from the mint.
        if a.get("to_token_address") == mint:
            kind = "buy"
        elif a.get("from_token_address") == mint:
            kind = "sell"
        else:
            return None
    if kind not in ("buy", "sell") or not item.get("id"):
        return None
    amount_key = "to_token_amount" if kind == "buy" else "from_token_amount"
    traded_mint = mint or a.get("to_token_address" if kind == "buy" else "from_token_address")
    wallet = a.get("tx_from_address")
    if not traded_mint or not wallet or not a.get("tx_hash") or not a.get("block_timestamp"):
        return None
    try:
        return TradeEvent(
            id=str(item["id"]),
            mint=traded_mint,
            pool_address=a.get("pool_address"),
            wallet=wallet,
            kind=kind,
            token_amount=Decimal(str(a[amount_key])),
            volume_usd=Decimal(str(a["volume_in_usd"])),
            block_time=_parse_time(a["block_timestamp"]),
            tx_hash=a["tx_hash"],
            source=SOURCE,
        )
    except (KeyError, InvalidOperation, ValueError):
        log.warning("trade_malformed", trade_id=item.get("id"))
        return None


def normalise_token_trades(raw: dict[str, Any], mint: str) -> list[TradeEvent]:
    events = (_to_event(item, mint) for item in raw.get("data") or [])
    return [e for e in events if e is not None]


def normalise_wallet_trades(raw: dict[str, Any], wallet: str) -> list[TradeEvent]:
    """Wallet trades span many tokens, so the mint comes from each record."""
    events = (_to_event(item, None) for item in raw.get("data") or [])
    return [e for e in events if e is not None and e.wallet == wallet]


async def persist_trades(session: AsyncSession, events: Iterable[TradeEvent]) -> int:
    """Insert, skipping ids already stored. Returns the number of new rows."""
    rows = {
        e.id: {
            "id": e.id,
            "mint": e.mint,
            "pool_address": e.pool_address,
            "wallet": e.wallet,
            "kind": e.kind,
            "token_amount": e.token_amount,
            "volume_usd": e.volume_usd,
            "block_time": e.block_time,
            "tx_hash": e.tx_hash,
            "source": e.source,
        }
        for e in events
    }
    if not rows:
        return 0
    stmt = (
        insert(TradeEventRow)
        .values(list(rows.values()))
        .on_conflict_do_nothing(index_elements=["id"])
        .returning(TradeEventRow.id)
    )
    result = await session.execute(stmt)
    return len(result.scalars().all())
