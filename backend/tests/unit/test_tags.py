from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.insights import rules
from app.intelligence.tags import Tag, classify_wallet
from app.intelligence.trades import TradeEvent

NOW = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
MINT = "MintA"
W = "Wallet1"


def trade(
    n: int,
    kind: str = "buy",
    usd: float | str = 100,
    mint: str = MINT,
    at: datetime | None = None,
) -> TradeEvent:
    return TradeEvent(
        id=f"id{n}",
        mint=mint,
        pool_address="pool",
        wallet=W,
        kind=kind,  # type: ignore[arg-type]
        token_amount=Decimal(1),
        volume_usd=Decimal(str(usd)),
        block_time=at or NOW - timedelta(hours=n),
        tx_hash=f"tx{n}",
        source="coingecko",
    )


def names(tags: list[Tag]) -> list[str]:
    return [t.tag for t in tags]


def test_constants_match_the_brief() -> None:
    assert rules.NET_FLOW_MIN_USD == 1000
    assert rules.FREQUENT_TRADES_7D == 50
    assert rules.LARGE_TRADE_MEDIAN_USD == 10000
    assert rules.EARLY_ENTRANT_HOURS == 24


def test_accumulator_at_threshold() -> None:
    tags = classify_wallet([trade(1, usd=500), trade(2, usd=500)], now=NOW, pool_created={})
    assert names(tags) == ["accumulator"]
    t = tags[0]
    assert (t.window, t.evidence_count, t.subject_mint) == ("7d", 2, MINT)
    assert t.evidence == ["tx1", "tx2"]  # most recent first


def test_accumulator_just_below_threshold_or_one_trade() -> None:
    assert (
        classify_wallet([trade(1, usd=500), trade(2, usd="499.99")], now=NOW, pool_created={}) == []
    )
    assert classify_wallet([trade(1, usd=5000)], now=NOW, pool_created={}) == []


def test_accumulator_net_flow_counts_sells() -> None:
    trades = [trade(1, usd=900), trade(2, usd=900), trade(3, "sell", usd=900)]
    assert classify_wallet(trades, now=NOW, pool_created={}) == []


def test_distributor_at_threshold_and_below() -> None:
    sells = [trade(1, "sell", 500), trade(2, "sell", 500)]
    assert names(classify_wallet(sells, now=NOW, pool_created={})) == ["distributor"]
    below = [trade(1, "sell", 500), trade(2, "sell", "499.99")]
    assert classify_wallet(below, now=NOW, pool_created={}) == []


def test_flow_is_per_token() -> None:
    trades = [trade(1, usd=500), trade(2, usd=500, mint="MintB")]
    assert classify_wallet(trades, now=NOW, pool_created={}) == []


def test_frequent_trader_at_and_below_threshold() -> None:
    def many(n: int) -> list[TradeEvent]:
        return [trade(i, "buy" if i % 2 else "sell", 1, mint=f"M{i}") for i in range(1, n + 1)]

    tags = classify_wallet(many(50), now=NOW, pool_created={})
    assert names(tags) == ["frequent_trader"]
    assert tags[0].evidence_count == 50 and len(tags[0].evidence) == 10
    assert tags[0].subject_mint is None
    assert classify_wallet(many(49), now=NOW, pool_created={}) == []


def test_large_trader_at_and_below_threshold() -> None:
    at = [trade(1, usd=10000), trade(2, usd=20000), trade(3, usd=100, mint="B")]
    assert "large_trader" in names(classify_wallet(at, now=NOW, pool_created={}))
    below = [trade(1, usd="9999.99"), trade(2, usd=20000), trade(3, usd=100, mint="B")]
    assert "large_trader" not in names(classify_wallet(below, now=NOW, pool_created={}))


def test_early_entrant_within_24h_and_just_after() -> None:
    created = NOW - timedelta(days=2)
    inside = trade(1, at=created + timedelta(hours=24))
    tags = classify_wallet([inside], now=NOW, pool_created={MINT: created})
    assert names(tags) == ["early_entrant"]
    assert tags[0].evidence == ["tx1"] and tags[0].subject_mint == MINT
    late = trade(1, at=created + timedelta(hours=24, seconds=1))
    assert classify_wallet([late], now=NOW, pool_created={MINT: created}) == []


def test_early_entrant_uses_first_buy_only() -> None:
    created = NOW - timedelta(days=2)
    later = trade(1, at=created + timedelta(hours=30))
    sell = trade(2, "sell", at=created + timedelta(hours=1))
    assert classify_wallet([later, sell], now=NOW, pool_created={MINT: created}) == []


def test_no_early_entrant_without_coverage() -> None:
    # pool created 10 days ago: before the 7-day window, so nothing is known about the first buy
    created = NOW - timedelta(days=10)
    t = trade(1, at=NOW - timedelta(days=6))
    assert classify_wallet([t], now=NOW, pool_created={MINT: created}) == []
    # a trade older than the window is ignored altogether
    old = trade(2, at=created + timedelta(hours=1))
    assert classify_wallet([old], now=NOW, pool_created={MINT: created}) == []
    # no pool_created entry: no tag
    assert classify_wallet([trade(3)], now=NOW, pool_created={}) == []


def test_early_entrant_needs_pool_inside_observed_page_when_truncated() -> None:
    # Pool created 36 h ago. The wallet's first seen buy is 30 h ago (6 h after creation).
    created = NOW - timedelta(hours=36)
    first = trade(1, at=created + timedelta(hours=6), usd=1)
    filler = [
        trade(100 + i, "sell", 1, mint=f"M{i}", at=NOW - timedelta(hours=3, minutes=i))
        for i in range(99)
    ]
    # A short page reaches back to now - 7 d, so the pool creation is covered.
    assert names(classify_wallet([first], now=NOW, pool_created={MINT: created})) == [
        "early_entrant"
    ]
    # A full page of 100 rows only reaches back to its oldest trade; with the oldest trade at
    # 30 h ago the pool was created before the observed window: no tag.
    # Here the oldest trade is `first` itself, so coverage starts after the pool's creation.
    full = [first, *filler]
    assert len(full) == rules.WALLET_TRADES_PAGE
    assert "early_entrant" not in names(
        classify_wallet(full, now=NOW, pool_created={MINT: created})
    )


def test_multi_label_accumulator_and_early_entrant() -> None:
    created = NOW - timedelta(days=2)
    trades = [
        trade(1, usd=600, at=created + timedelta(hours=1)),
        trade(2, usd=600, at=created + timedelta(hours=2)),
    ]
    tags = classify_wallet(trades, now=NOW, pool_created={MINT: created})
    assert names(tags) == ["accumulator", "early_entrant"]


def test_evidence_capped_at_ten_most_recent_first_and_deterministic() -> None:
    trades = [trade(i, usd=200) for i in range(1, 16)]
    a = classify_wallet(trades, now=NOW, pool_created={})
    b = classify_wallet(list(reversed(trades)), now=NOW, pool_created={})
    assert a == b
    assert a[0].evidence_count == 15
    assert a[0].evidence == [f"tx{i}" for i in range(1, 11)]


def test_trades_older_than_seven_days_are_ignored() -> None:
    old = [
        trade(1, usd=900, at=NOW - timedelta(days=8)),
        trade(2, usd=900, at=NOW - timedelta(days=9)),
    ]
    assert classify_wallet(old, now=NOW, pool_created={}) == []


def test_tag_names_avoid_identity_words() -> None:
    banned = ("whale", "insider", "bot", "sniper", "manipulator")
    from typing import get_args

    for name in get_args(Tag.__dataclass_fields__["tag"].type):
        assert not any(b in name for b in banned)
