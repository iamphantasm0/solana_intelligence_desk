import os
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import fakeredis
import pytest
import respx
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.coingecko import CoinGeckoClient, get_coingecko
from app.db import get_session
from app.main import create_app
from app.models import Token, TokenTracking
from app.models import TradeEvent as TradeEventRow
from app.models.observation import Observation
from app.redis import get_redis
from app.reports.narrative import advice_words
from tests.conftest import load_fixture
from tests.support import BASE, WSOL, make_client

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL not set"),
]

WALLET = "HYe4vSaEGqQKnDrxWDrk3o5H2gznv7qtij5G6NNG8WHd"
MINT = "HZ1JovNiVvGrGNiiYvEozEVgZ58xaU3RKwX8eACQBCt3"
OC = f"{BASE}/onchain/networks/solana"
PNL_URL = f"{BASE}/onchain/wallets/{WALLET}/pnl"
TRADES_URL = f"{OC}/wallets/{WALLET}/trades"


@dataclass
class Env:
    http: AsyncClient
    session: AsyncSession
    redis: fakeredis.FakeAsyncRedis


async def _no_sleep(_: float) -> None:
    return None


@pytest.fixture
async def env(session: AsyncSession) -> AsyncIterator[Env]:
    cg, redis, _settings, http = make_client()
    cg._sleep = _no_sleep
    app = create_app()

    async def _session() -> AsyncIterator[AsyncSession]:
        yield session

    async def _redis() -> Any:
        return redis

    async def _cg() -> CoinGeckoClient:
        return cg

    app.dependency_overrides[get_session] = _session
    app.dependency_overrides[get_redis] = _redis
    app.dependency_overrides[get_coingecko] = _cg
    session.add(Token(mint=MINT, symbol="LONG", name="Longtail", tracking=TokenTracking.none))
    await session.flush()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield Env(c, session, redis)
    await http.aclose()


def swap(i: int, *, kind: str = "buy", usd: float = 600.0, minutes_ago: int = 5) -> dict[str, Any]:
    """A wallet trade of MINT against SOL, `minutes_ago` before now."""
    at = datetime.now(UTC) - timedelta(minutes=minutes_ago + i)
    tx = f"tx{i:03d}" + "x" * 40
    buy = kind == "buy"
    return {
        "id": f"solana_{1000 + i}_{tx}_1_{i}",
        "type": "trade",
        "attributes": {
            "pool_address": "PoolAddr1111111111111111111111111111111111",
            "block_timestamp": at.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "tx_hash": tx,
            "tx_from_address": WALLET,
            "kind": kind,
            "from_token_address": WSOL if buy else MINT,
            "to_token_address": MINT if buy else WSOL,
            "from_token_amount": "1",
            "to_token_amount": "1",
            "volume_in_usd": str(usd),
            "is_anomalous": False,
        },
    }


def trades_doc(rows: list[dict[str, Any]]) -> dict[str, Any]:
    return {"data": rows, "meta": {"next_cursor": None}}


async def count(env: Env, model: Any, *where: Any) -> int:
    return await env.session.scalar(select(func.count()).select_from(model).where(*where)) or 0


async def test_wallet_profile_empty_wallet_has_coverage_note(env: Env) -> None:
    with respx.mock(assert_all_called=False) as router:
        router.get(TRADES_URL).mock(
            return_value=Response(200, json=load_fixture("wallet_trades_0"))
        )
        router.get(PNL_URL).mock(return_value=Response(200, json=load_fixture("wallet_pnl_1")))
        r = await env.http.get(f"/api/v1/wallets/{WALLET}")
    assert r.status_code == 200
    body = r.json()
    assert body["address"] == WALLET
    assert body["activity"]["trades_7d"] == 0
    assert body["activity"]["last_trade_at"] is None
    assert body["tags"] == []
    assert body["recent_trades"] == []
    assert body["coverage"]["window"] == "7d"
    assert body["coverage"]["trades_seen"] == 0
    assert body["coverage"]["source"] == "coingecko_wallet_trades"
    assert body["coverage"]["note"]
    assert body["read"] and body["read"][0]["kind"] == "fact"
    assert await count(env, Observation, Observation.subject_type == "wallet") == 0
    # PnL is CoinGecko's own, passed through unchanged and labelled by the page.
    assert body["pnl"]["total_realized_usd"] == pytest.approx(22682674.913446266)


async def test_wallet_profile_is_charged_to_the_per_ip_upstream_miss_limit(env: Env) -> None:
    # Wallet routes are never exempt (only tracked-token routes are): their upstream misses
    # count against the caller's UPSTREAM_MISS bucket.
    with respx.mock(assert_all_called=False) as router:
        router.get(TRADES_URL).mock(
            return_value=Response(200, json=load_fixture("wallet_trades_0"))
        )
        router.get(PNL_URL).mock(return_value=Response(200, json=load_fixture("wallet_pnl_1")))
        r = await env.http.get(f"/api/v1/wallets/{WALLET}")
    assert r.status_code == 200
    keys = [k.decode() async for k in env.redis.scan_iter("rl:upstream_miss:*")]
    assert keys, "wallet upstream misses were not charged to the per-IP bucket"
    counts = [int(await env.redis.get(k) or 0) for k in keys]
    assert sum(counts) >= 1


async def test_wallet_profile_invalid_address_422(env: Env) -> None:
    r = await env.http.get("/api/v1/wallets/not-a-solana-address")
    assert r.status_code == 422


async def test_wallet_profile_pnl_unavailable_still_200(env: Env) -> None:
    rows = [swap(i) for i in range(3)]
    with respx.mock(assert_all_called=False) as router:
        router.get(TRADES_URL).mock(return_value=Response(200, json=trades_doc(rows)))
        router.get(PNL_URL).mock(return_value=Response(404, json={"error": "nope"}))
        r = await env.http.get(f"/api/v1/wallets/{WALLET}")
    assert r.status_code == 200
    body = r.json()
    assert body["pnl"] is None
    assert body["unavailable"] == {"pnl": "data_unavailable"}
    assert body["activity"]["trades_7d"] == 3
    assert len(body["recent_trades"]) == 3
    assert body["recent_trades"][0]["symbol"] == "LONG"


async def test_wallet_profile_implausible_pnl_is_hidden_with_reason(env: Env) -> None:
    rows = [swap(i) for i in range(3)]
    huge = load_fixture("wallet_pnl_1")
    huge["data"]["attributes"]["total_realized_pnl_usd"] = "165000000"
    huge["data"]["attributes"]["total_unrealized_pnl_usd"] = "95470000000"
    with respx.mock(assert_all_called=False) as router:
        router.get(TRADES_URL).mock(return_value=Response(200, json=trades_doc(rows)))
        router.get(PNL_URL).mock(return_value=Response(200, json=huge))
        r = await env.http.get(f"/api/v1/wallets/{WALLET}")
    assert r.status_code == 200
    body = r.json()
    assert body["pnl"] is None
    assert body["unavailable"] == {"pnl": "implausible_values"}


async def test_wallet_profile_tags_persistence_and_bounded_observations(env: Env) -> None:
    rows = [swap(i) for i in range(4)]  # four $600 buys of one token: net $2,400
    with respx.mock(assert_all_called=False) as router:
        router.get(TRADES_URL).mock(return_value=Response(200, json=trades_doc(rows)))
        router.get(PNL_URL).mock(return_value=Response(200, json=load_fixture("wallet_pnl_1")))
        r = await env.http.get(f"/api/v1/wallets/{WALLET}")
        assert r.status_code == 200
        body = r.json()
        assert [t["tag"] for t in body["tags"]] == ["accumulator"]
        tag = body["tags"][0]
        assert tag["subject_mint"] == MINT
        assert tag["evidence_count"] == 4 and len(tag["evidence"]) == 4
        assert body["activity"]["buy_usd_7d"] == pytest.approx(2400.0)
        assert body["activity"]["net_usd_7d"] == pytest.approx(2400.0)
        assert body["activity"]["median_trade_usd"] == pytest.approx(600.0)
        assert body["activity"]["tokens_7d"] == 1 and body["activity"]["pools_7d"] == 1
        assert body["coverage"]["trades_seen"] == 4
        assert not body["coverage"]["truncated"]
        assert advice_words(s["text"] for s in body["read"]) == []
        text = " ".join(s["text"] for s in body["read"]).lower()
        for word in ("whale", "insider", "bot", "sniper", "manipulator"):
            assert word not in text
        assert await count(env, TradeEventRow, TradeEventRow.wallet == WALLET) == 4
        wallet_obs = select(Observation).where(Observation.subject_type == "wallet")
        obs = (await env.session.scalars(wallet_obs)).all()
        assert [o.kind for o in obs] == ["wallet.tag.accumulator"]
        assert obs[0].subject_id == WALLET
        # A repeat request is served from cache: no duplicate trades or observations.
        await env.http.get(f"/api/v1/wallets/{WALLET}")
        assert await count(env, TradeEventRow, TradeEventRow.wallet == WALLET) == 4
        assert await count(env, Observation, Observation.subject_type == "wallet") == 1


async def test_wallet_profile_full_page_is_flagged_truncated(env: Env) -> None:
    rows = [swap(i, usd=10.0) for i in range(100)]
    with respx.mock(assert_all_called=False) as router:
        router.get(TRADES_URL).mock(return_value=Response(200, json=trades_doc(rows)))
        router.get(PNL_URL).mock(return_value=Response(200, json=load_fixture("wallet_pnl_1")))
        body = (await env.http.get(f"/api/v1/wallets/{WALLET}")).json()
    assert body["coverage"]["truncated"] is True
    assert "latest 100 trades" in body["coverage"]["note"]
    assert len(body["recent_trades"]) == 25


async def test_wallet_profile_trades_unavailable_is_502(env: Env) -> None:
    with respx.mock(assert_all_called=False) as router:
        router.get(TRADES_URL).mock(return_value=Response(404, json={"error": "nope"}))
        router.get(PNL_URL).mock(return_value=Response(200, json=load_fixture("wallet_pnl_1")))
        r = await env.http.get(f"/api/v1/wallets/{WALLET}")
    assert r.status_code in (404, 502, 503)


async def _seed_pair(env: Env, other: str) -> None:
    now = datetime.now(UTC)
    for i, mint in enumerate(["CoMintAAA", "CoMintBBB", "CoMintCCC"]):
        at = now - timedelta(hours=i + 1)
        for who, delta in ((WALLET, 0), (other, 3)):
            env.session.add(
                TradeEventRow(
                    id=f"cot-{who}-{mint}",
                    mint=mint,
                    pool_address=None,
                    wallet=who,
                    kind="buy",
                    token_amount=1,
                    volume_usd=10,
                    block_time=at + timedelta(minutes=delta),
                    tx_hash=f"cotx-{who}-{mint}",
                    source="coingecko",
                )
            )
    env.session.add(Token(mint="CoMintAAA", symbol="AAA", name="A", tracking=TokenTracking.none))
    await env.session.flush()


async def test_wallet_profile_includes_co_traders(env: Env) -> None:
    other = "OtherCoTraderWallet1111111111111111111111111"
    await _seed_pair(env, other)
    with respx.mock(assert_all_called=False) as router:
        router.get(TRADES_URL).mock(
            return_value=Response(200, json=load_fixture("wallet_trades_0"))
        )
        router.get(PNL_URL).mock(return_value=Response(200, json=load_fixture("wallet_pnl_1")))
        r = await env.http.get(f"/api/v1/wallets/{WALLET}")
    assert r.status_code == 200
    body = r.json()
    assert "co_trading" not in body["unavailable"]
    [row] = body["co_traders"]
    assert row["address"] == other
    assert row["explorer_url"] == f"https://solscan.io/account/{other}"
    assert row["token_count"] == 3 and row["paired_trades"] == 3
    assert [t["mint"] for t in row["tokens"]] == ["CoMintAAA", "CoMintBBB", "CoMintCCC"]
    assert row["tokens"][0]["symbol"] == "AAA" and row["tokens"][1]["symbol"] is None
    assert (
        row["evidence"][0]["explorer_url"]
        == f"https://solscan.io/tx/{row['evidence'][0]['tx_hash']}"
    )
    # Co-trading is a signal, never an observation.
    assert await count(env, Observation, Observation.kind.like("%co_trad%")) == 0


async def test_wallet_profile_co_trading_failure_is_unavailable_not_500(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sqlalchemy.exc import OperationalError

    async def boom(*_a: Any, **_k: Any) -> None:
        raise OperationalError("select", {}, Exception("db down"))

    monkeypatch.setattr("app.services.wallets.co_trader_rows", boom)
    with respx.mock(assert_all_called=False) as router:
        router.get(TRADES_URL).mock(
            return_value=Response(200, json=load_fixture("wallet_trades_0"))
        )
        router.get(PNL_URL).mock(return_value=Response(200, json=load_fixture("wallet_pnl_1")))
        r = await env.http.get(f"/api/v1/wallets/{WALLET}")
    assert r.status_code == 200
    body = r.json()
    assert body["co_traders"] == []
    assert body["unavailable"] == {"co_trading": "data_unavailable"}
