"""Indicator functions: pure, no I/O. Each returns a ``Metric`` carrying its source; a value is
never NaN or Infinity, and a missing input gives ``value=None`` with a plain reason code."""

import math
import statistics
from collections.abc import Sequence
from datetime import date, timedelta

from app.domain.schemas import Metric

METHODOLOGY_VERSION = "1.1"

SOURCE_AGGREGATE = "coingecko_aggregate"
SOURCE_TOP_POOL = "onchain_top_pool"
SOURCE_ONCHAIN = "onchain"

MIN_HISTORY_DAYS = 3
BASELINE_DAYS = 7
STALE_AFTER_DAYS = 2
UNUSUAL_MIN_VALUE = 1.0
UNUSUAL_MIN_VOLUME_USD = 100_000.0
# A near-zero median makes the ratio meaningless (a $5 baseline gives "+281,404%").
VOLUME_MEDIAN_FLOOR_USD = 10_000.0


def _num(v: float | int | None) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    f = float(v)
    return f if math.isfinite(f) else None


def _ok(value: float, source: str) -> Metric:
    # Guard the quotient itself: a huge finite ratio can still overflow to inf.
    return (
        Metric(value=value, source=source)
        if math.isfinite(value)
        else _none("data_unavailable", source)
    )


def _none(reason: str, source: str) -> Metric:
    return Metric(value=None, reason=reason, source=source)


def volume_vs_median(
    vol_24h: float | None,
    prior_daily: Sequence[float],
    source: str,
    *,
    newest_day: date | None = None,
    today: date | None = None,
) -> Metric:
    """``vol_24h / median(last 7 complete UTC days) - 1``. ``prior_daily`` is oldest first.
    ``newest_day`` (the newest complete day in ``prior_daily``) and ``today`` enable the
    ``baseline_stale`` check."""
    vol = _num(vol_24h)
    if vol is None:
        return _none("data_unavailable", source)
    days = [d for d in (_num(v) for v in prior_daily) if d is not None][-BASELINE_DAYS:]
    if len(days) < MIN_HISTORY_DAYS:
        return _none("insufficient_history", source)
    if (
        newest_day is not None
        and today is not None
        and newest_day < today - timedelta(days=STALE_AFTER_DAYS)
    ):
        return _none("baseline_stale", source)
    median = statistics.median(days)
    if median <= 0:
        return _none("zero_baseline", source)
    if median < VOLUME_MEDIAN_FLOOR_USD:
        return _none("baseline_too_low", source)
    return _ok(vol / median - 1.0, source)


def is_unusual(value: float | None, vol_24h: float | None) -> bool:
    """Flag when volume is at least double its median and not trivially small."""
    v, vol = _num(value), _num(vol_24h)
    return (
        v is not None
        and vol is not None
        and v >= UNUSUAL_MIN_VALUE
        and vol >= (UNUSUAL_MIN_VOLUME_USD)
    )


def dex_volume_to_liquidity(dex_vol_24h: float | None, liquidity_usd: float | None) -> Metric:
    vol, liq = _num(dex_vol_24h), _num(liquidity_usd)
    if liq is None or liq <= 0:
        return _none("no_liquidity", SOURCE_ONCHAIN)
    if vol is None:
        return _none("data_unavailable", SOURCE_ONCHAIN)
    return _ok(vol / liq, SOURCE_ONCHAIN)


def top_pool_share(reserves: Sequence[float | None]) -> Metric:
    values = [r for r in (_num(x) for x in reserves) if r is not None and r > 0]
    total = sum(values)
    if not values or total <= 0:
        return _none("no_pools", SOURCE_ONCHAIN)
    return _ok(max(values) / total, SOURCE_ONCHAIN)


def buy_sell_ratio(buys: int | None, sells: int | None) -> Metric:
    b, s = _num(buys), _num(sells)
    if b is None or s is None:
        return _none("data_unavailable", SOURCE_ONCHAIN)
    if s == 0:
        return _none("no_sells", SOURCE_ONCHAIN)
    return _ok(b / s, SOURCE_ONCHAIN)


def not_meaningful(source: str) -> Metric:
    return _none("not_meaningful_for_base_asset", source)
