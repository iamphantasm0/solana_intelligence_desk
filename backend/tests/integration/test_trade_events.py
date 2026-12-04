import os
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.intelligence.trades import TradeEvent, persist_trades
from app.models import TradeEvent as TradeEventRow

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL not set"),
]


def event(i: int) -> TradeEvent:
    return TradeEvent(
        id=f"trade-idem-{i}",
        mint="M",
        pool_address=None,
        wallet="W",
        kind="buy",
        token_amount=Decimal("1.5"),
        volume_usd=Decimal("10.25"),
        block_time=datetime(2026, 12, 4, 10, 0, tzinfo=UTC),
        tx_hash=f"tx{i}",
        source="coingecko",
    )


async def test_persist_trades_is_idempotent(session: AsyncSession) -> None:
    events = [event(1), event(2)]
    assert await persist_trades(session, events) == 2
    assert await persist_trades(session, events) == 0
    assert await persist_trades(session, [event(2), event(3)]) == 1
    count = await session.scalar(
        select(func.count()).select_from(TradeEventRow).where(TradeEventRow.wallet == "W")
    )
    assert count == 3


async def test_persist_trades_empty(session: AsyncSession) -> None:
    assert await persist_trades(session, []) == 0
