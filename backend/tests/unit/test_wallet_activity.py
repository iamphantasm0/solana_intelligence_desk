"""Per-wallet flows from trades, and holder concentration."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest

from app.intelligence.trades import TradeEvent
from app.intelligence.wallet_activity import (
    concentration_evidence,
    holder_concentration,
    summarise_traders,
)
from tests.conftest import load_fixture

T0 = datetime(2026, 12, 4, 10, 0, tzinfo=UTC)


def ev(i: int, wallet: str, kind: str, usd: str, minutes: int = 0) -> TradeEvent:
    return TradeEvent(
        id=f"t{i}",
        mint="M",
        pool_address=None,
        wallet=wallet,
        kind=kind,  # type: ignore[arg-type]
        token_amount=Decimal(1),
        volume_usd=Decimal(usd),
        block_time=T0 + timedelta(minutes=minutes),
        tx_hash=f"tx{i}",
        source="coingecko",
    )


def test_summarise_exact_totals() -> None:
    events = [
        ev(1, "A", "buy", "100", 0),
        ev(2, "A", "sell", "30", 1),
        ev(3, "B", "buy", "50", 2),
        ev(4, "C", "sell", "20", 3),
        ev(5, "D", "buy", "10", 9),
        ev(6, "D", "sell", "10", 4),  # flat: neither net buyer nor net seller
    ]
    s = summarise_traders(events)
    assert (s.trade_count, s.distinct_wallets, s.buyer_wallets) == (6, 4, 3)
    assert (s.net_buyer_wallets, s.net_seller_wallets) == (2, 1)
    assert (s.total_buy_usd, s.total_sell_usd) == (160.0, 60.0)
    assert s.top5_buy_share == 1.0  # three buyers only
    assert (s.window_start, s.window_end) == (T0, T0 + timedelta(minutes=9))
    a = s.wallets[0]
    assert (a.address, a.buys, a.sells, a.buy_usd, a.sell_usd, a.net_usd) == (
        "A",
        1,
        1,
        100.0,
        30.0,
        70.0,
    )


def test_top5_buy_share_counts_five_largest_buyers() -> None:
    events = [ev(i, f"W{i}", "buy", str(usd)) for i, usd in enumerate([50, 20, 10, 8, 7, 3, 2], 1)]
    s = summarise_traders(events)
    assert s.top5_buy_share == pytest.approx(95 / 100)


def test_ties_ordered_by_usd_then_address() -> None:
    events = [
        ev(1, "Z", "buy", "10"),
        ev(2, "B", "buy", "10"),
        ev(3, "M", "buy", "25"),
        ev(4, "A", "sell", "10"),
    ]
    s = summarise_traders(events)
    assert [w.address for w in s.wallets] == ["M", "A", "B", "Z"]
    ev_wallets = [w["address"] for w in concentration_evidence(events)["wallets"]]
    assert ev_wallets == ["M", "B", "Z"]


def test_empty_list() -> None:
    s = summarise_traders([])
    assert (s.trade_count, s.distinct_wallets, s.buyer_wallets) == (0, 0, 0)
    assert (s.net_buyer_wallets, s.net_seller_wallets) == (0, 0)
    assert s.top5_buy_share is None
    assert s.window_start is None and s.window_end is None
    assert s.wallets == []


def test_sells_only_has_no_share() -> None:
    assert summarise_traders([ev(1, "A", "sell", "5")]).top5_buy_share is None


def test_wallets_capped_at_ten() -> None:
    s = summarise_traders([ev(i, f"W{i:02d}", "buy", "1") for i in range(15)])
    assert s.distinct_wallets == 15 and len(s.wallets) == 10


def test_evidence_has_three_sample_hashes_per_wallet() -> None:
    events = [ev(i, "A", "buy", "1") for i in range(5)] + [ev(9, "B", "buy", "1")]
    e = concentration_evidence(events)
    assert e["wallets"][0]["address"] == "A"
    assert e["wallets"][0]["tx_hashes"] == ["tx0", "tx1", "tx2"]
    assert e["trade_count"] == 6


def holders_raw(
    percentages: list[Any], updated: str | None = "2026-12-04T10:29:02.014Z"
) -> dict[str, Any]:
    return {
        "data": {
            "attributes": {
                "last_updated_at": updated,
                "holders": [
                    {
                        "rank": i,
                        "address": f"H{i}",
                        "label": None,
                        "percentage": p,
                        "amount": "5",
                        "value": "7",
                    }
                    for i, p in enumerate(percentages, 1)
                ],
            }
        }
    }


def test_holder_concentration_values() -> None:
    h = holder_concentration(holders_raw(["5.5"] * 12))
    assert h.top10_pct == pytest.approx(55.0)
    assert h.top40_pct == pytest.approx(66.0)  # twelve rows of 5.5
    assert len(h.holders) == 12 and h.holders[0].explorer_url == "https://solscan.io/account/H1"
    assert h.last_updated_at == datetime(2026, 12, 4, 10, 29, 2, 14000, tzinfo=UTC)


def test_holder_concentration_bad_data() -> None:
    assert holder_concentration(None).top10_pct is None
    assert holder_concentration(holders_raw(["60", "60"])).top10_pct is None  # sums past 100%
    assert holder_concentration(holders_raw(["5", None])).top10_pct is None  # a missing share


def test_holder_concentration_fixture() -> None:
    h = holder_concentration(load_fixture("onchain_token_top_holders_longtail"))
    assert h.top10_pct is not None and h.top40_pct is not None
    assert 0 < h.top10_pct <= h.top40_pct <= 100
    assert len(h.holders) == 10  # the recording holds ten rows
