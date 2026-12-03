"""Per-endpoint cache policy: single source of truth (seconds)."""

from dataclasses import dataclass

MIN = 60
HOUR = 3600
DAY = 86400


@dataclass(frozen=True)
class CachePolicy:
    fresh_ttl: int
    max_stale: int


POLICIES: dict[str, CachePolicy] = {
    "coins_list": CachePolicy(24 * HOUR, 7 * DAY),
    "coins_markets_category": CachePolicy(5 * MIN, 30 * MIN),
    "coins_markets_ids": CachePolicy(30 * MIN, 90 * MIN),
    # Stablecoin category membership: read once a day by the registry job.
    "coins_markets_category_members": CachePolicy(DAY, 48 * HOUR),
    "onchain_tokens_multi": CachePolicy(10 * MIN, 30 * MIN),
    "onchain_tokens_multi_watch": CachePolicy(30 * MIN, 90 * MIN),
    "market_chart_daily_baseline": CachePolicy(DAY, 48 * HOUR),
    "pool_ohlcv_day": CachePolicy(DAY, 48 * HOUR),
    "coin_detail": CachePolicy(5 * MIN, 24 * HOUR),
    "market_chart_1d": CachePolicy(5 * MIN, 30 * MIN),
    "market_chart_long": CachePolicy(30 * MIN, 6 * HOUR),
    "trending_pools": CachePolicy(2 * MIN, 15 * MIN),
    "onchain_token": CachePolicy(60, 15 * MIN),
    "onchain_token_info": CachePolicy(HOUR, 7 * DAY),
    "onchain_token_pools": CachePolicy(60, 15 * MIN),
    "onchain_pool": CachePolicy(60, 15 * MIN),
    "pool_ohlcv_hour": CachePolicy(5 * MIN, HOUR),
    "onchain_token_trades": CachePolicy(30, 5 * MIN),
    "search": CachePolicy(5 * MIN, HOUR),
    "onchain_search_pools": CachePolicy(5 * MIN, HOUR),
}
