"""Behaviour tags for a wallet, read from its trades of the last 7 days. Pure: no I/O.

Tags describe what the trades show, never who the wallet is. They are multi-label and
deterministic, carry no score, and cite transaction hashes as evidence. CoinGecko PnL is not
used (see docs/methodology.md, "Wallet tags").
"""

import statistics
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Literal

from app.insights import rules
from app.intelligence.trades import TradeEvent

TagName = Literal["accumulator", "distributor", "frequent_trader", "large_trader", "early_entrant"]
WINDOW = f"{rules.TAG_WINDOW_DAYS}d"


@dataclass(frozen=True)
class Tag:
    tag: TagName
    window: str
    evidence_count: int  # trades supporting the tag; may exceed len(evidence)
    evidence: list[str]  # tx hashes, most recent first, at most TAG_EVIDENCE_MAX
    subject_mint: str | None


def _newest_first(trades: list[TradeEvent]) -> list[TradeEvent]:
    return sorted(trades, key=lambda t: (t.block_time, t.tx_hash, t.id), reverse=True)


def _make(tag: TagName, support: list[TradeEvent], mint: str | None) -> Tag:
    ordered = _newest_first(support)
    hashes: list[str] = []
    for t in ordered:
        if t.tx_hash not in hashes:
            hashes.append(t.tx_hash)
    return Tag(tag, WINDOW, len(support), hashes[: rules.TAG_EVIDENCE_MAX], mint)


def _coverage_start(trades: list[TradeEvent], window_start: datetime) -> datetime:
    """Earliest moment the observed trades can speak for.

    Normally the start of the 7-day window. A full page of rows means older trades were cut
    off, so coverage only starts at the earliest trade seen. The later of the two is used.
    """
    if len(trades) >= rules.WALLET_TRADES_PAGE:
        return max(window_start, min(t.block_time for t in trades))
    return window_start


def classify_wallet(
    trades: list[TradeEvent], *, now: datetime, pool_created: dict[str, datetime]
) -> list[Tag]:
    window_start = now - timedelta(days=rules.TAG_WINDOW_DAYS)
    coverage_start = _coverage_start(trades, window_start)
    recent = [t for t in trades if window_start <= t.block_time <= now]
    tags: list[Tag] = []

    by_mint: dict[str, list[TradeEvent]] = defaultdict(list)
    for t in recent:
        by_mint[t.mint].append(t)

    for mint in sorted(by_mint):
        group = by_mint[mint]
        buys = [t for t in group if t.kind == "buy"]
        sells = [t for t in group if t.kind == "sell"]
        net = sum((t.volume_usd for t in buys), Decimal(0)) - sum(
            (t.volume_usd for t in sells), Decimal(0)
        )
        if net >= rules.NET_FLOW_MIN_USD and len(buys) >= rules.NET_FLOW_MIN_TRADES:
            tags.append(_make("accumulator", buys, mint))
        elif -net >= rules.NET_FLOW_MIN_USD and len(sells) >= rules.NET_FLOW_MIN_TRADES:
            tags.append(_make("distributor", sells, mint))

    if len(recent) >= rules.FREQUENT_TRADES_7D:
        tags.append(_make("frequent_trader", recent, None))

    if recent:
        median = statistics.median(t.volume_usd for t in recent)
        if median >= rules.LARGE_TRADE_MEDIAN_USD:
            big = [t for t in recent if t.volume_usd >= rules.LARGE_TRADE_MEDIAN_USD]
            tags.append(_make("large_trader", big, None))

    for mint in sorted(by_mint):
        created = pool_created.get(mint)
        # No coverage unless the pool was created inside the observed window.
        if created is None or created < coverage_start or created > now:
            continue
        first_buy = min(
            (t for t in by_mint[mint] if t.kind == "buy"),
            key=lambda t: (t.block_time, t.tx_hash),
            default=None,
        )
        if first_buy is None:
            continue
        gap = first_buy.block_time - created
        if timedelta(0) <= gap <= timedelta(hours=rules.EARLY_ENTRANT_HOURS):
            tags.append(_make("early_entrant", [first_buy], mint))

    order = {
        "accumulator": 0,
        "distributor": 1,
        "frequent_trader": 2,
        "large_trader": 3,
        "early_entrant": 4,
    }
    return sorted(tags, key=lambda t: (order[t.tag], t.subject_mint or ""))
