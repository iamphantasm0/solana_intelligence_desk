import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.intelligence.relationships import co_trading_pairs
from app.models import TradeEvent as TradeEventRow

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL not set"),
]

NOW = datetime.now(UTC).replace(microsecond=0)
SUBJECT = "CoTradeSubjectWallet"
_n = 0


async def trade(
    session: AsyncSession, wallet: str, mint: str, at: datetime, tx: str | None = None
) -> str:
    global _n
    _n += 1
    tx = tx or f"tx-{wallet}-{mint}-{_n}"
    session.add(
        TradeEventRow(
            id=f"co-{_n}-{wallet}-{mint}",
            mint=mint,
            pool_address=None,
            wallet=wallet,
            kind="buy",
            token_amount=Decimal(1),
            volume_usd=Decimal(10),
            block_time=at,
            tx_hash=tx,
            source="coingecko",
        )
    )
    await session.flush()
    return tx


async def together(
    session: AsyncSession, other: str, mints: list[str], offset: timedelta = timedelta(minutes=2)
) -> None:
    for i, m in enumerate(mints):
        at = NOW - timedelta(hours=i + 1)
        await trade(session, SUBJECT, m, at)
        await trade(session, other, m, at + offset)


async def test_three_distinct_tokens_qualifies(session: AsyncSession) -> None:
    await together(session, "other-a", ["M1", "M2", "M3"])
    out = await co_trading_pairs(session, SUBJECT)
    assert [c.wallet for c in out] == ["other-a"]
    c = out[0]
    assert c.tokens == ["M1", "M2", "M3"]
    assert c.paired_trades == 3
    assert len(c.evidence) == 3
    assert c.first_seen < c.last_seen


async def test_two_tokens_does_not_qualify(session: AsyncSession) -> None:
    await together(session, "other-a", ["M1", "M2"])
    assert await co_trading_pairs(session, SUBJECT) == []


async def test_many_trades_of_one_token_is_not_three_tokens(session: AsyncSession) -> None:
    for i in range(5):
        at = NOW - timedelta(hours=i)
        await trade(session, SUBJECT, "M1", at)
        await trade(session, "other-a", "M1", at)
    assert await co_trading_pairs(session, SUBJECT) == []


async def test_window_boundary_is_inclusive_at_ten_minutes(session: AsyncSession) -> None:
    await together(session, "exact", ["M1", "M2", "M3"], timedelta(minutes=10))
    await together(session, "before", ["M1", "M2", "M3"], timedelta(minutes=-10))
    await together(session, "late", ["M1", "M2", "M3"], timedelta(minutes=10, seconds=1))
    await together(session, "early", ["M1", "M2", "M3"], -timedelta(minutes=10, seconds=1))
    out = await co_trading_pairs(session, SUBJECT)
    assert sorted(c.wallet for c in out) == ["before", "exact"]


async def test_one_token_outside_the_window_drops_a_pair_below_three(session: AsyncSession) -> None:
    await together(session, "other-a", ["M1", "M2"])
    at = NOW - timedelta(hours=9)
    await trade(session, SUBJECT, "M3", at)
    await trade(session, "other-a", "M3", at + timedelta(minutes=11))
    assert await co_trading_pairs(session, SUBJECT) == []


async def test_subject_is_never_its_own_co_trader(session: AsyncSession) -> None:
    for i, m in enumerate(["M1", "M2", "M3"]):
        at = NOW - timedelta(hours=i + 1)
        await trade(session, SUBJECT, m, at)
        await trade(session, SUBJECT, m, at + timedelta(minutes=1))
    assert await co_trading_pairs(session, SUBJECT) == []


async def test_ordering_and_cap(session: AsyncSession) -> None:
    for i in range(12):
        await together(session, f"w{i:02d}", ["M1", "M2", "M3"])
    await together(session, "wide", ["M1", "M2", "M3", "M4"])
    out = await co_trading_pairs(session, SUBJECT)
    assert len(out) == 10
    assert out[0].wallet == "wide"  # most distinct tokens first
    assert [c.wallet for c in out[1:]] == [f"w{i:02d}" for i in range(9)]  # then by address


async def test_paired_trade_count_breaks_ties(session: AsyncSession) -> None:
    await together(session, "aaa", ["M1", "M2", "M3"])
    await together(session, "zzz", ["M1", "M2", "M3"])
    at = NOW - timedelta(hours=1)
    await trade(session, "zzz", "M1", at + timedelta(minutes=3))  # a second paired trade
    out = await co_trading_pairs(session, SUBJECT)
    assert [c.wallet for c in out] == ["zzz", "aaa"]
    assert out[0].paired_trades == 4


async def test_evidence_cap_and_deterministic_order(session: AsyncSession) -> None:
    mints = ["M1", "M2", "M3", "M4", "M5"]
    for m in mints:
        for j in range(5):
            at = NOW - timedelta(hours=1, minutes=j * 30)
            await trade(session, SUBJECT, m, at, tx=f"s-{m}-{j}")
            await trade(session, "other-a", m, at, tx=f"o-{m}-{j}")
    first = await co_trading_pairs(session, SUBJECT)
    second = await co_trading_pairs(session, SUBJECT)
    assert first == second
    ev = first[0].evidence
    assert len(ev) == 10
    assert len(set(ev)) == 10
    per_token = {m: [h for h in ev if f"-{m}-" in h] for m in mints}
    assert all(len(v) <= 3 for v in per_token.values())
    assert first[0].paired_trades == 25


async def test_trades_older_than_30_days_are_ignored(session: AsyncSession) -> None:
    for i, m in enumerate(["M1", "M2", "M3"]):
        at = NOW - timedelta(days=31, hours=i)
        await trade(session, SUBJECT, m, at)
        await trade(session, "other-a", m, at)
    assert await co_trading_pairs(session, SUBJECT) == []
