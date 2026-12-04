from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.reports.narrative import advice_words
from app.services.alerts import (
    KIND_LIQUIDITY_DROP,
    KIND_VOLUME_SURGE,
    alert_sentence,
    liquidity_drop_pct,
    pick_comparison,
    volume_surge_hit,
)

NOW = datetime(2026, 12, 4, 14, 12, tzinfo=UTC)


def test_volume_surge_fires_at_exactly_threshold() -> None:
    assert volume_surge_hit(1.0) is True


def test_volume_surge_does_not_fire_just_below() -> None:
    assert volume_surge_hit(0.99) is False


def test_missing_volume_vs_median_gives_no_alert() -> None:
    assert volume_surge_hit(None) is False


def test_liquidity_drop_fires_at_exactly_twenty_percent() -> None:
    assert liquidity_drop_pct(Decimal("800"), Decimal("1000")) == Decimal("20")


def test_liquidity_drop_does_not_fire_at_19_99_percent() -> None:
    assert liquidity_drop_pct(Decimal("8001"), Decimal("10000")) is None


def test_liquidity_drop_ignores_rises_and_empty_comparisons() -> None:
    assert liquidity_drop_pct(Decimal("1200"), Decimal("1000")) is None
    assert liquidity_drop_pct(Decimal("0"), Decimal("0")) is None


def _snap(hours_ago: float) -> tuple[datetime, Decimal]:
    return NOW - timedelta(hours=hours_ago), Decimal("1000")


def test_no_snapshot_in_20_to_28h_window_gives_no_comparison() -> None:
    assert pick_comparison([_snap(1), _snap(19.9), _snap(28.1), _snap(40)], NOW) is None
    assert pick_comparison([], NOW) is None


def test_comparison_is_the_snapshot_nearest_24h_inside_the_window() -> None:
    picked = pick_comparison([_snap(20), _snap(23), _snap(25.5), _snap(28)], NOW)
    assert picked == _snap(23)
    assert pick_comparison([_snap(20)], NOW) == _snap(20)
    assert pick_comparison([_snap(28)], NOW) == _snap(28)


def test_sentences_are_factual_and_free_of_advice_words() -> None:
    sentences = [
        alert_sentence(KIND_VOLUME_SURGE, {"multiple": 2.4}, NOW),
        alert_sentence(KIND_VOLUME_SURGE, {"multiple": 12.0}, NOW),
        alert_sentence(KIND_LIQUIDITY_DROP, {"drop_pct": 23.4}, NOW),
        alert_sentence(KIND_LIQUIDITY_DROP, {"drop_pct": 20.0}, NOW),
        alert_sentence("alert.unknown", {}, NOW),
    ]
    assert advice_words(sentences) == []
    assert sentences[0] == "Trading volume reached 2.4× its usual daily level (14:12 UTC)."
    assert sentences[2] == (
        "Total pool liquidity reported by CoinGecko fell 23% compared with about 24 hours earlier."
    )


@pytest.mark.parametrize("bad", [{}, {"multiple": "x"}])
def test_sentence_survives_malformed_evidence(bad: dict[str, object]) -> None:
    assert alert_sentence(KIND_VOLUME_SURGE, bad, NOW)


async def test_job_ignores_the_budget_guard_and_swallows_errors() -> None:
    from typing import Any

    from app.worker import jobs

    class Broken:
        def __call__(self) -> Any:
            raise RuntimeError("db down")

    class NoBudget:
        async def allow(self, _: str) -> bool:  # pragma: no cover
            raise AssertionError("evaluate_alerts makes no upstream calls: no budget check")

    await jobs.evaluate_alerts({"sessionmaker": Broken(), "redis": None, "budget": NoBudget()})
