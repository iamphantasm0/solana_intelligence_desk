"""Pure day-attribution rules that turn raw CoinGecko history into complete UTC days.

Both functions return ascending ``[(day, volume_usd)]`` of complete days only, at most
``KEEP_DAYS``, and never raise on malformed points.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

from app.domain.schemas import normalise_pairs, to_float, to_int

KEEP_DAYS = 7
DAY_MS = 86_400_000


def daily_volumes_from_market_chart(raw: Any, now: datetime) -> list[tuple[date, float]]:
    """``market_chart?days=8&interval=daily`` ``total_volumes``.

    Points sit at 00:00 UTC plus one live "now" point; any point not exactly at midnight is
    dropped (so is a point in the future). A midnight point at day D is the rolling 24h volume
    ending at D 00:00, so it belongs to day D-1.
    """
    series = raw.get("total_volumes") if isinstance(raw, Mapping) else None
    now_ms = int(now.timestamp() * 1000)
    out: dict[date, float] = {}
    for ts_ms, vol in normalise_pairs(series):
        if ts_ms % DAY_MS != 0 or ts_ms > now_ms:
            continue
        midnight = datetime.fromtimestamp(ts_ms / 1000, UTC).date()
        out[midnight - timedelta(days=1)] = vol
    return sorted(out.items())[-KEEP_DAYS:]


def daily_volumes_from_pool_ohlcv(raw: Any, now: datetime) -> list[tuple[date, float]]:
    """Pool ``ohlcv/day`` response (``ohlcv_list`` newest first, ``[ts_s, o, h, l, c, v]``).

    Index 0 is normally the current partial day. Candles are dropped by date (today or later),
    which removes it and, unlike a blind index-0 drop, keeps yesterday when today has no trades.
    A candle's timestamp is the day start, so its day is ``date(ts)``; volume is index 5.
    """
    attrs = ((raw.get("data") or {}).get("attributes") or {}) if isinstance(raw, Mapping) else {}
    candles = attrs.get("ohlcv_list")
    today = now.astimezone(UTC).date()
    out: dict[date, float] = {}
    for c in candles if isinstance(candles, list) else []:
        if not isinstance(c, list | tuple) or len(c) < 6:
            continue
        ts, vol = to_int(c[0]), to_float(c[5])
        if ts is None or vol is None:
            continue
        day = datetime.fromtimestamp(ts, UTC).date()
        if day < today:
            out[day] = vol
    return sorted(out.items())[-KEEP_DAYS:]


@dataclass(frozen=True)
class Baseline:
    """Complete-day volumes (oldest first) from one source, plus the pool they came from."""

    source: str
    pool_address: str | None
    days: list[tuple[date, float]]
