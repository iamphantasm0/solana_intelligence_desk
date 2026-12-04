"""Co-trading: other wallets seen trading the same tokens at about the same time as a wallet.

This is a timing signal over the ``trade_events`` SID has stored, nothing more. Co-timing is not
common ownership and says nothing about who controls either wallet.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models.trade_event import TradeEvent as TradeEventRow

WINDOW = timedelta(minutes=10)
MIN_TOKENS = 3
LOOKBACK = timedelta(days=30)  # only the subject wallet's trades this recent are scanned
MAX_CO_TRADERS = 10
EVIDENCE_PER_TOKEN = 3
EVIDENCE_MAX = 10


@dataclass(frozen=True)
class CoTrader:
    wallet: str
    tokens: list[str]  # mints, sorted
    paired_trades: int
    evidence: list[str]  # tx hashes of the co-trader's paired trades
    first_seen: datetime
    last_seen: datetime


def _evidence(by_mint: dict[str, list[str]]) -> list[str]:
    """Newest-first per token, at most 3 each, taken round-robin across tokens (sorted by mint)
    so no token crowds the rest out, and at most 10 overall."""
    queues = [by_mint[m][:EVIDENCE_PER_TOKEN] for m in sorted(by_mint)]
    out: list[str] = []
    for rank in range(EVIDENCE_PER_TOKEN):
        for q in queues:
            if rank < len(q) and q[rank] not in out:
                out.append(q[rank])
    return out[:EVIDENCE_MAX]


async def co_trading_pairs(
    session: AsyncSession,
    wallet: str,
    *,
    window: timedelta = WINDOW,
    min_tokens: int = MIN_TOKENS,
    now: datetime | None = None,
) -> list[CoTrader]:
    """Wallets with a trade in the same token within ``window`` (inclusive) of one of
    ``wallet``'s trades, on at least ``min_tokens`` distinct tokens. Best first: most distinct
    tokens, then most paired trades, then address; at most 10."""
    since = (now or datetime.now(UTC)) - LOOKBACK
    a = aliased(TradeEventRow)
    b = aliased(TradeEventRow)
    pair = (
        a.wallet == wallet,
        a.block_time >= since,
        b.mint == a.mint,
        b.wallet != wallet,
        b.block_time.between(a.block_time - window, a.block_time + window),
    )
    n_tokens = func.count(distinct(b.mint))
    n_trades = func.count(distinct(b.id))
    ranked = (
        select(
            b.wallet,
            n_tokens.label("n_tokens"),
            n_trades.label("n_trades"),
            func.min(b.block_time).label("first_seen"),
            func.max(b.block_time).label("last_seen"),
        )
        .select_from(a)
        .join(b, b.mint == a.mint)
        .where(*pair)
        .group_by(b.wallet)
        .having(n_tokens >= min_tokens)
        .order_by(n_tokens.desc(), n_trades.desc(), b.wallet)
        .limit(MAX_CO_TRADERS)
    )
    heads = (await session.execute(ranked)).all()
    if not heads:
        return []

    paired = (
        select(b.wallet, b.mint, b.tx_hash, b.block_time)
        .select_from(a)
        .join(b, b.mint == a.mint)
        .where(*pair, b.wallet.in_([h.wallet for h in heads]))
        .distinct()
        .order_by(b.wallet, b.mint, b.block_time.desc(), b.tx_hash)
    )
    hashes: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    for w, mint, tx, _at in (await session.execute(paired)).all():
        if tx not in hashes[w][mint]:
            hashes[w][mint].append(tx)

    return [
        CoTrader(
            wallet=h.wallet,
            tokens=sorted(hashes[h.wallet]),
            paired_trades=h.n_trades,
            evidence=_evidence(hashes[h.wallet]),
            first_seen=h.first_seen,
            last_seen=h.last_seen,
        )
        for h in heads
    ]
