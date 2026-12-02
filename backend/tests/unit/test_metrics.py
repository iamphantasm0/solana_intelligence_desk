import json
import math
from datetime import UTC, date, datetime

from app.analytics.baselines import daily_volumes_from_market_chart, daily_volumes_from_pool_ohlcv
from app.analytics.metrics import (
    METHODOLOGY_VERSION,
    buy_sell_ratio,
    dex_volume_to_liquidity,
    is_unusual,
    not_meaningful,
    top_pool_share,
    volume_vs_median,
)
from tests.conftest import load_fixture

AGG = "coingecko_aggregate"
TODAY = date(2026, 12, 2)


def test_methodology_version() -> None:
    assert METHODOLOGY_VERSION == "1.1"


def test_volume_vs_median_exact() -> None:
    m = volume_vs_median(30_000, [10_000] * 7, AGG)
    assert m.value == 2.0 and m.reason is None and m.source == AGG


def test_volume_vs_median_uses_last_seven_and_median() -> None:
    # only the newest 7 count: the leading 1e9 is ignored; median of 1..7 is 4
    m = volume_vs_median(80_000, [1e9, 10_000, 20_000, 30_000, 40_000, 50_000, 60_000, 70_000], AGG)
    assert m.value == 1.0


def test_volume_vs_median_baseline_too_low() -> None:
    m = volume_vs_median(1_000_000, [5_000] * 7, AGG)
    assert m.value is None and m.reason == "baseline_too_low" and m.source == AGG
    assert volume_vs_median(30_000, [10_000] * 7, AGG).value == 2.0  # at the floor is allowed
    # insufficient history is reported before the floor, zero before the floor too
    assert volume_vs_median(1, [5_000] * 2, AGG).reason == "insufficient_history"
    assert volume_vs_median(1, [0] * 7, AGG).reason == "zero_baseline"


def test_volume_vs_median_reasons() -> None:
    assert volume_vs_median(30_000, [100, 100], AGG).reason == "insufficient_history"
    assert volume_vs_median(30_000, [10_000] * 3, AGG).value == 2.0  # exactly 3 days is enough
    assert volume_vs_median(30_000, [0, 0, 0, 0], AGG).reason == "zero_baseline"
    assert volume_vs_median(None, [10_000] * 7, AGG).reason == "data_unavailable"
    assert volume_vs_median(float("nan"), [10_000] * 7, AGG).reason == "data_unavailable"
    stale = volume_vs_median(30_000, [10_000] * 7, AGG, newest_day=date(2026, 11, 29), today=TODAY)
    assert stale.reason == "baseline_stale" and stale.value is None
    fresh = volume_vs_median(30_000, [10_000] * 7, AGG, newest_day=date(2026, 12, 1), today=TODAY)
    assert fresh.value == 2.0
    edge = volume_vs_median(30_000, [10_000] * 7, AGG, newest_day=date(2026, 11, 30), today=TODAY)
    assert edge.value == 2.0  # exactly today - 2 days is not yet stale


def test_is_unusual() -> None:
    assert is_unusual(1.5, 50_000) is False
    assert is_unusual(1.0, 100_000) is True
    assert is_unusual(0.99, 5e6) is False
    assert is_unusual(None, 5e6) is False
    assert is_unusual(2.0, None) is False


def test_metrics_zero_liquidity_returns_none() -> None:
    for liq in (0, None, 0.0):
        m = dex_volume_to_liquidity(1_000, liq)
        assert m.value is None and m.reason == "no_liquidity"
    assert dex_volume_to_liquidity(500, 1000).value == 0.5


def test_top_pool_share() -> None:
    assert top_pool_share([50, 30, 20]).value == 0.5
    assert top_pool_share([]).reason == "no_pools"
    assert top_pool_share([0, 0]).reason == "no_pools"
    assert top_pool_share([None, 10.0]).value == 1.0


def test_buy_sell_ratio() -> None:
    assert buy_sell_ratio(10, 0).reason == "no_sells"
    assert buy_sell_ratio(10, 4).value == 2.5
    assert buy_sell_ratio(None, 4).reason == "data_unavailable"


def test_not_meaningful() -> None:
    m = not_meaningful("onchain")
    assert m.value is None and m.reason == "not_meaningful_for_base_asset"


def test_metric_carries_source() -> None:
    assert volume_vs_median(30_000, [10_000] * 7, "onchain_top_pool").source == "onchain_top_pool"
    assert volume_vs_median(None, [], AGG).source == AGG
    assert dex_volume_to_liquidity(1, 0).source == "onchain"
    assert top_pool_share([]).source == "onchain"
    assert buy_sell_ratio(1, 0).source == "onchain"
    assert not_meaningful("x").source == "x"


def test_values_are_never_nan_or_inf() -> None:
    nasty = [float("nan"), float("inf"), -float("inf"), 1e308, 0.0, None]
    for a in nasty:
        for b in nasty:
            for m in (
                dex_volume_to_liquidity(a, b),
                volume_vs_median(a, [b or 0.0] * 7, AGG),
                top_pool_share([a, b]),
            ):
                assert m.value is None or math.isfinite(m.value)
            json.dumps(buy_sell_ratio(1, 3).model_dump(), allow_nan=False)
    assert dex_volume_to_liquidity(1e308, 1e-300).value is None  # overflow is not served


# -- day attribution -----------------------------------------------------------------------


def _ms(y: int, m: int, d: int, h: int = 0, mi: int = 0) -> int:
    return int(datetime(y, m, d, h, mi, tzinfo=UTC).timestamp() * 1000)


NOW = datetime(2026, 12, 2, 18, 5, tzinfo=UTC)


def test_market_chart_live_point_dropped() -> None:
    raw = {
        "total_volumes": [
            [_ms(2026, 12, 1), 100.0],
            [_ms(2026, 12, 2), 200.0],
            [_ms(2026, 12, 2, 18, 5), 999.0],  # live "now" point
        ]
    }
    out = daily_volumes_from_market_chart(raw, NOW)
    assert out == [(date(2026, 11, 30), 100.0), (date(2026, 12, 1), 200.0)]
    assert all(v != 999.0 for _, v in out)


def test_market_chart_midnight_point_belongs_to_previous_day() -> None:
    out = daily_volumes_from_market_chart({"total_volumes": [[_ms(2026, 12, 2), 5.0]]}, NOW)
    assert out == [(date(2026, 12, 1), 5.0)]


def test_market_chart_just_after_midnight_two_near_midnight_points() -> None:
    now = datetime(2026, 12, 2, 0, 3, tzinfo=UTC)
    raw = {"total_volumes": [[_ms(2026, 12, 2), 7.0], [_ms(2026, 12, 2, 0, 3), 8.0]]}
    assert daily_volumes_from_market_chart(raw, now) == [(date(2026, 12, 1), 7.0)]


def test_market_chart_fixture_keeps_last_seven_complete_days() -> None:
    raw = load_fixture("market_chart_solana_8d_daily")
    out = daily_volumes_from_market_chart(raw, datetime(2026, 12, 2, 18, 10, tzinfo=UTC))
    assert len(out) == 7
    assert out[-1][0] == date(2026, 12, 1) and out[0][0] == date(2026, 11, 25)
    live = raw["total_volumes"][-1][1]
    assert live not in [v for _, v in out]


def test_market_chart_garbage_is_ignored() -> None:
    assert daily_volumes_from_market_chart(None, NOW) == []
    assert daily_volumes_from_market_chart({"total_volumes": [["x", 1], [1], None]}, NOW) == []


def _candle(y: int, m: int, d: int, vol: float | None) -> list[float | int | None]:
    ts = int(datetime(y, m, d, tzinfo=UTC).timestamp())
    return [ts, 1, 2, 0.5, 1.5, vol]


def test_baseline_excludes_partial_today() -> None:
    # (market-chart side is covered by test_market_chart_live_point_dropped)
    raw = {
        "data": {
            "attributes": {
                "ohlcv_list": [
                    _candle(2026, 12, 2, 580_838.0),  # today, partial
                    _candle(2026, 12, 1, 1_337_996.0),
                    _candle(2026, 11, 30, 900.0),
                ]
            }
        }
    }
    out = daily_volumes_from_pool_ohlcv(raw, NOW)
    assert out == [(date(2026, 11, 30), 900.0), (date(2026, 12, 1), 1_337_996.0)]


def test_pool_ohlcv_keeps_yesterday_when_today_has_no_candle() -> None:
    raw = {"data": {"attributes": {"ohlcv_list": [_candle(2026, 12, 1, 10.0)]}}}
    assert daily_volumes_from_pool_ohlcv(raw, NOW) == [(date(2026, 12, 1), 10.0)]


def test_pool_ohlcv_limits_to_seven_and_skips_bad_candles() -> None:
    candles: list[object] = [_candle(2026, 12, 2, 1.0)]
    candles += [_candle(2026, 11, 30 - i, float(i + 1)) if i < 30 else None for i in range(10)]
    candles += [[1, 2, 3], "x", _candle(2026, 11, 1, None)]
    out = daily_volumes_from_pool_ohlcv({"data": {"attributes": {"ohlcv_list": candles}}}, NOW)
    assert len(out) == 7 and out[-1][0] == date(2026, 11, 30)
    assert daily_volumes_from_pool_ohlcv({}, NOW) == []
