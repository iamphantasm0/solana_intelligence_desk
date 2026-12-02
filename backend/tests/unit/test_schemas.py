import math
from typing import Any

import base58
import pytest

from app.domain.schemas import (
    is_solana_address,
    normalise_market_row,
    normalise_multi,
    normalise_pool,
    to_float,
)
from tests.conftest import load_fixture

LONG = (
    "16101624945.73065301633140562218765189059079495458453364190197295452831540946783173840"
    "099941829320613402714115348910257493129150644"
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, None),
        ("", None),
        ("0", 0.0),
        ("abc", None),
        ("NaN", None),
        ("inf", None),
        ("-Infinity", None),
        (LONG, 16101624945.730654),
        (7, 7.0),
        (1.5, 1.5),
        (float("nan"), None),
        (float("inf"), None),
        (True, None),
        ({}, None),
        (10**400, None),
    ],
)
def test_normalise_handles_null_and_string_numbers(raw: Any, expected: float | None) -> None:
    got = to_float(raw)
    assert got == expected
    assert got is None or math.isfinite(got)


def test_normalise_market_row_with_null_and_string_fields() -> None:
    q = normalise_market_row(
        {"id": "x", "current_price": "1.5", "market_cap": None, "total_volume": "0", "image": ""}
    )
    assert q.price_usd == 1.5
    assert q.market_cap_usd is None
    assert q.volume_24h_usd == 0.0
    assert q.image_url is None
    assert q.change_24h_pct is None


def test_normalise_market_row_fixture() -> None:
    rows = [normalise_market_row(r) for r in load_fixture("coins_markets_solana_ecosystem")]
    assert rows[0].coingecko_id == "tether"
    assert rows[0].change_7d_pct == 0.0044
    assert rows[0].market_cap_rank == 3


def test_is_solana_address() -> None:
    assert is_solana_address("So11111111111111111111111111111111111111112")
    assert is_solana_address("JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN")
    short = base58.b58encode(bytes([1]) * 31).decode()
    assert len(short) >= 32  # long enough, but decodes to 31 bytes
    assert not is_solana_address(short)
    assert not is_solana_address("0" + "So1111111111111111111111111111111111111112")  # '0'
    assert not is_solana_address("So1111111111111111111111111111111111111111l")  # 'l'
    assert not is_solana_address("\U0001f680" * 40)
    assert not is_solana_address("")
    assert not is_solana_address("a" * 100)


def test_normalise_multi_joins_top_pool_from_included() -> None:
    out = normalise_multi(load_fixture("onchain_tokens_multi_top_pools"))
    assert len(out) == 5
    sol = out["So11111111111111111111111111111111111111112"]
    assert sol.price_usd == pytest.approx(72.135473063)
    assert sol.liquidity_usd == pytest.approx(1.6101624945730653e10)
    assert sol.volume_24h_usd == pytest.approx(2528355575.18761)
    assert sol.top_pool is not None
    assert sol.top_pool.address == "uuWsyu7hG5dxzjtMNeh9U3SCsh2uDLEnprh59DQxwmm"
    assert sol.top_pool.name == "MONERO / SOL"
    assert sol.top_pool.dex == "raydium-clmm"
    assert sol.top_pool.buys_24h == 44
    assert sol.top_pool.sells_24h == 165
    assert sol.top_pool.reserve_usd == pytest.approx(2314214295.432)


def test_normalise_multi_without_included_pool() -> None:
    raw = load_fixture("onchain_tokens_multi_top_pools")
    raw["included"] = []
    out = normalise_multi(raw)
    assert all(v.top_pool is None for v in out.values())
    assert out["So11111111111111111111111111111111111111112"].price_usd is not None


def test_normalise_pool() -> None:
    pool = normalise_pool(load_fixture("onchain_pool")["data"])
    assert pool.address == "uuWsyu7hG5dxzjtMNeh9U3SCsh2uDLEnprh59DQxwmm"
    assert pool.base_mint == "ENN6skdFnsBefgFARCK7AhncBezy6RxHkduqkEGCJnKv"
    assert pool.quote_mint == "So11111111111111111111111111111111111111112"
    assert pool.dex == "raydium-clmm"
    assert pool.buys_24h == 165
    assert pool.sells_24h == 44
    assert pool.created_at is not None
    assert pool.price_usd == pytest.approx(361.386238320937)
