from datetime import UTC, date, datetime, timedelta

from app.analytics.baselines import Baseline
from app.domain.schemas import MarketQuote, OnchainStats, PoolRow, TopPool
from app.models import Token
from app.services.indicators import DetailParts, compute_indicators
from tests.support import WSOL, mint

NOW = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)


def days(newest: date) -> list[tuple[date, float]]:
    return [(newest - timedelta(days=6 - i), 100.0) for i in range(7)]


def fresh(source: str, pool: str | None = None) -> Baseline:
    return Baseline(source, pool, days(date(2026, 12, 1)))


def pool(addr: str, reserve: float, vol: float, buys: int, sells: int) -> PoolRow:
    return PoolRow(
        address=addr, reserve_usd=reserve, volume_24h_usd=vol, buys_24h=buys, sells_24h=sells
    )


def test_listed_uses_market_volume_and_ignores_onchain_baseline() -> None:
    token = Token(mint=mint(1), coingecko_id="x", symbol="X", name="X")
    parts = DetailParts(MarketQuote(coingecko_id="x", volume_24h_usd=300.0), None, None)
    ok = compute_indicators(token, parts, None, fresh("coingecko_aggregate"), NOW)
    assert ok["volume_vs_median"].value == 2.0
    assert ok["volume_vs_median"].source == "coingecko_aggregate"
    mixed = compute_indicators(token, parts, None, fresh("onchain_top_pool", "p"), NOW)
    assert mixed["volume_vs_median"].reason == "insufficient_history"  # foreign source unused


def test_unlisted_uses_pinned_pool_volume_and_flags_a_changed_pool() -> None:
    token = Token(mint=mint(2), coingecko_id=None, symbol="U", name="U")
    pools = [pool("A", 100, 300.0, 6, 3), pool("B", 50, 9e9, 1, 1)]
    onchain = OnchainStats(volume_24h_usd=9e9, liquidity_usd=150.0)  # token-level, never compared
    parts = DetailParts(None, onchain, "A")
    ok = compute_indicators(token, parts, pools, fresh("onchain_top_pool", "A"), NOW)
    assert ok["volume_vs_median"].value == 2.0  # pool A's 300, not the token's 9e9
    assert ok["top_pool_share"].value == 100 / 150
    assert ok["buy_sell_ratio"].value == 7 / 4
    assert ok["dex_volume_to_liquidity"].value == 9e9 / 150.0
    moved = compute_indicators(token, parts, pools, fresh("onchain_top_pool", "Z"), NOW)
    assert moved["volume_vs_median"].reason == "top_pool_changed"


def test_baseline_older_than_48h_is_stale() -> None:
    token = Token(mint=mint(1), coingecko_id="x", symbol="X", name="X")
    parts = DetailParts(MarketQuote(coingecko_id="x", volume_24h_usd=300.0), None, None)
    old = Baseline("coingecko_aggregate", None, days(date(2026, 11, 29)))
    assert compute_indicators(token, parts, None, old, NOW)["volume_vs_median"].reason == (
        "baseline_stale"
    )


def test_base_asset_on_chain_not_meaningful_but_volume_kept() -> None:
    token = Token(mint=WSOL, coingecko_id="solana", symbol="SOL", name="Solana")
    top = TopPool(address="P", volume_24h_usd=1.0)
    parts = DetailParts(
        MarketQuote(coingecko_id="solana", volume_24h_usd=300.0),
        OnchainStats(volume_24h_usd=1.0, liquidity_usd=1.0, top_pool=top),
        "P",
    )
    out = compute_indicators(
        token, parts, [pool("P", 1, 1, 1, 1)], fresh("coingecko_aggregate"), NOW
    )
    assert out["volume_vs_median"].value == 2.0
    assert {
        out[k].reason for k in ("dex_volume_to_liquidity", "top_pool_share", "buy_sell_ratio")
    } == {"not_meaningful_for_base_asset"}
