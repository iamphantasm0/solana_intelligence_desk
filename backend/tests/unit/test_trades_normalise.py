from copy import deepcopy
from datetime import UTC, datetime
from decimal import Decimal

from app.intelligence.trades import normalise_token_trades, normalise_wallet_trades
from tests.conftest import load_fixture

PYTH = "HZ1JovNiVvGrGNiiYvEozEVgZ58xaU3RKwX8eACQBCt3"


def test_normalise_token_trades_maps_fixture() -> None:
    raw = load_fixture("onchain_token_trades_longtail")
    events = normalise_token_trades(raw, PYTH)
    assert len(events) == len(raw["data"]) == 10
    first, attrs = events[0], raw["data"][0]["attributes"]
    assert first.id == raw["data"][0]["id"]
    assert first.mint == PYTH
    assert first.wallet == attrs["tx_from_address"]
    assert first.kind == "buy"
    assert first.token_amount == Decimal("259.565496")
    assert first.volume_usd == Decimal(attrs["volume_in_usd"])
    assert isinstance(first.volume_usd, Decimal)
    assert first.block_time == datetime(2026, 12, 4, 10, 30, 9, tzinfo=UTC)
    assert first.tx_hash == attrs["tx_hash"]
    assert first.pool_address == attrs["pool_address"]
    assert first.source == "coingecko"
    assert {e.kind for e in events} <= {"buy", "sell"}


def test_normalise_token_trades_drops_anomalous_and_malformed() -> None:
    raw = deepcopy(load_fixture("onchain_token_trades_longtail"))
    raw["data"][0]["attributes"]["is_anomalous"] = True
    del raw["data"][1]["attributes"]["volume_in_usd"]
    events = normalise_token_trades(raw, PYTH)
    assert len(events) == 8
    assert raw["data"][0]["id"] not in {e.id for e in events}


def test_normalise_token_trades_sell_uses_from_amount() -> None:
    raw = deepcopy(load_fixture("onchain_token_trades_longtail"))
    attrs = raw["data"][0]["attributes"]
    attrs["kind"] = "sell"
    attrs["from_token_address"], attrs["to_token_address"] = PYTH, attrs["from_token_address"]
    attrs["from_token_amount"] = "12.5"
    assert normalise_token_trades(raw, PYTH)[0].token_amount == Decimal("12.5")


def test_normalise_wallet_trades_uses_traded_token_and_pool() -> None:
    raw = load_fixture("wallet_trades_1")
    wallet = raw["data"][0]["attributes"]["tx_from_address"]
    events = normalise_wallet_trades(raw, wallet)
    assert len(events) == 10
    e = events[0]
    assert e.wallet == wallet
    assert e.mint == raw["data"][0]["attributes"]["to_token_address"]
    assert e.pool_address == raw["data"][0]["attributes"]["pool_address"]
    assert e.token_amount == Decimal("0.00453649")


def test_normalise_wallet_trades_empty() -> None:
    assert normalise_wallet_trades(load_fixture("wallet_trades_0"), "w") == []


def test_normalise_token_trades_derives_side_from_mint_sol_fixture() -> None:
    sol = "So11111111111111111111111111111111111111112"
    raw = load_fixture("onchain_token_trades_sol")
    events = normalise_token_trades(raw, sol)
    assert len(events) == 5
    for e, item in zip(events, raw["data"], strict=True):
        a = item["attributes"]
        assert e.mint == sol
        if a["to_token_address"] == sol:
            assert e.kind == "buy" and e.token_amount == Decimal(a["to_token_amount"])
        else:
            assert e.kind == "sell" and e.token_amount == Decimal(a["from_token_amount"])


def test_normalise_token_trades_skips_records_without_the_mint() -> None:
    raw = load_fixture("onchain_token_trades_sol")
    assert normalise_token_trades(raw, PYTH) == []
