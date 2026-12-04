"""Wallet sentences: exact text per branch, and never advice or character labels."""

import re
from datetime import UTC, datetime, timedelta

import pytest

from app.domain.schemas import HolderRow, HolderSummary, TraderSummary
from app.insights.wallets import wallet_read
from app.reports.narrative import advice_words

T0 = datetime(2026, 12, 4, 10, 0, tzinfo=UTC)
BANNED = re.compile(r"\b(whale|insider|bot|sniper|manipulat\w*|smart money)\b", re.IGNORECASE)


def summary(**kw: object) -> TraderSummary:
    base: dict[str, object] = {
        "trade_count": 300,
        "distinct_wallets": 40,
        "buyer_wallets": 25,
        "net_buyer_wallets": 22,
        "net_seller_wallets": 15,
        "total_buy_usd": 1000.0,
        "total_sell_usd": 800.0,
        "top5_buy_share": 0.623,
        "window_start": T0,
        "window_end": T0 + timedelta(minutes=9),
    }
    base.update(kw)
    return TraderSummary(**base)


def holders(n: int = 40, top10: float | None = 48.3) -> HolderSummary:
    rows = [HolderRow(rank=i, address=f"H{i}", explorer_url="u") for i in range(1, n + 1)]
    return HolderSummary(top10_pct=top10, top40_pct=70.0, holders=rows)


def texts(s: TraderSummary | None, h: HolderSummary | None) -> list[str]:
    return [x.text for x in wallet_read(s, h)]


def test_full_read() -> None:
    out = wallet_read(summary(), holders())
    assert [(s.kind, s.text) for s in out] == [
        (
            "analysis",
            "Five wallets made 62% of the buying in the latest 300 trades (about 9 minutes).",
        ),
        (
            "fact",
            "Of 40 wallets trading, 22 bought more than they sold and 15 sold more "
            "than they bought.",
        ),
        ("fact", "The ten largest holders own 48.3% of supply."),
    ]


def test_few_buyers() -> None:
    out = texts(summary(buyer_wallets=3, top5_buy_share=1.0), None)
    assert (
        out[0] == "Three wallets made all of the buying in the latest 300 trades (about 9 minutes)."
    )
    assert texts(summary(buyer_wallets=1, top5_buy_share=1.0), None)[0].startswith(
        "One wallet made all"
    )


def test_thin_sample_has_no_activity_sentences() -> None:
    assert texts(summary(trade_count=19), None) == []
    assert texts(summary(trade_count=19), holders()) == [
        "The ten largest holders own 48.3% of supply."
    ]


def test_no_buys_skips_concentration_only() -> None:
    out = texts(summary(buyer_wallets=0, top5_buy_share=None), None)
    assert len(out) == 1 and out[0].startswith("Of 40 wallets")


def test_few_holders_listed() -> None:
    assert texts(None, holders(n=4, top10=30.0)) == ["The four listed holders own 30.0% of supply."]
    assert texts(None, holders(n=1, top10=30.0)) == ["The only listed holder owns 30.0% of supply."]


def test_missing_inputs() -> None:
    assert wallet_read(None, None) == []
    assert wallet_read(None, holders(top10=None)) == []


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        (T0, T0 + timedelta(seconds=20), "(under a minute)"),
        (T0, T0 + timedelta(minutes=1), "(about 1 minute)"),
        (T0, T0 + timedelta(hours=3), "(about 3 hours)"),
        (T0, T0 + timedelta(days=3), "(about 3 days)"),
        (None, None, "the latest 300 trades."),
    ],
)
def test_window_wording(start: datetime | None, end: datetime | None, expected: str) -> None:
    assert expected in texts(summary(window_start=start, window_end=end), None)[0]


def test_wallet_read_has_no_advice_words() -> None:
    variants = [
        (summary(), holders()),
        (summary(buyer_wallets=3, top5_buy_share=1.0), holders(n=4, top10=30.0)),
        (
            summary(buyer_wallets=1, top5_buy_share=1.0, window_start=None, window_end=None),
            holders(n=1),
        ),
        (summary(distinct_wallets=1, net_buyer_wallets=1, net_seller_wallets=0), None),
        (summary(window_end=T0 + timedelta(days=3)), None),
        (summary(trade_count=5), holders()),
        (None, holders()),
    ]
    all_texts = [t for s, h in variants for t in texts(s, h)]
    assert len(all_texts) >= 10
    assert advice_words(all_texts) == []
    assert not [t for t in all_texts if BANNED.search(t)]
