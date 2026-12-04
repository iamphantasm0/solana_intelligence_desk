import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import fakeredis
import httpx
import pytest
import respx
from structlog.testing import capture_logs

from app.coingecko import UpstreamBadRequest, UpstreamBudgetExceeded, UpstreamUnavailable
from app.coingecko.policies import POLICIES
from app.config import Settings
from app.jupiter import ORDER_PATH, USDC_MINT, JupiterClient, build_jupiter_client

KEY = "jup-super-secret-key-456"
BASE = "https://api.jup.ag"
JUP = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"
FIXTURES = Path(__file__).parent.parent / "fixtures" / "jupiter"


def fixture(name: str) -> Any:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def make(
    key: str | None = KEY,
) -> tuple[JupiterClient, fakeredis.FakeAsyncRedis, httpx.AsyncClient]:
    settings = Settings(_env_file=None, COINGECKO_API_KEY="cg", JUPITER_API_KEY=key)
    redis = fakeredis.FakeAsyncRedis()
    http = httpx.AsyncClient()
    client = build_jupiter_client(settings, redis, http)

    async def no_sleep(_: float) -> None:
        return None

    client._sleep = no_sleep
    return client, redis, http


def test_policy_and_settings() -> None:
    assert (POLICIES["jupiter_quote"].fresh_ttl, POLICIES["jupiter_quote"].max_stale) == (60, 600)
    s = Settings(_env_file=None, COINGECKO_API_KEY="cg")
    assert s.JUPITER_API_KEY is None
    assert s.JUPITER_RATE_LIMIT_PER_SEC == 1


async def test_jupiter_client_quote_only() -> None:
    client, _redis, http = make()
    assert client.available
    with respx.mock(assert_all_called=False) as router:
        route = router.get(f"{BASE}{ORDER_PATH}").mock(
            return_value=httpx.Response(200, json=fixture("quote_v2_order_jup"))
        )
        # Any other path (swap, transaction, v1 quote) would be an unmocked call and fail.
        got = await client.quote(JUP, USDC_MINT, 4_192_527_848)
        assert got.data["outAmount"] == "964019293"
        assert got.data["transaction"] is None
        assert route.call_count == 1
        sent = route.calls[0].request
        assert sent.url.path == "/swap/v2/order"
        assert dict(sent.url.params) == {
            "inputMint": JUP,
            "outputMint": USDC_MINT,
            "amount": "4192527848",
        }
        assert "taker" not in sent.url.params
        assert sent.headers["x-api-key"] == KEY
        assert [c.request.url.path for c in router.calls] == ["/swap/v2/order"]
        # Second call is served from the cache.
        again = await client.quote(JUP, USDC_MINT, 4_192_527_848)
        assert route.call_count == 1 and not again.stale
    await http.aclose()


async def test_jupiter_key_never_in_logs(caplog: pytest.LogCaptureFixture) -> None:
    client, _redis, http = make()
    with respx.mock(assert_all_called=False) as router, capture_logs() as events:
        caplog.set_level("DEBUG")
        router.get(f"{BASE}{ORDER_PATH}").mock(
            side_effect=[httpx.Response(500), httpx.Response(500)]
        )
        with pytest.raises(UpstreamUnavailable):
            await client.quote(JUP, USDC_MINT, 1)
        router.get(f"{BASE}{ORDER_PATH}").mock(return_value=httpx.Response(400, json={"e": 1}))
        with pytest.raises(UpstreamBadRequest):
            await client.quote(JUP, USDC_MINT, 2)
    blob = json.dumps(events, default=str) + caplog.text + repr(client) + repr(vars(client).keys())
    assert KEY not in blob
    assert "x-api-key" not in blob.lower()
    assert events  # something was logged, without the key
    await http.aclose()


async def test_jupiter_non_json_2xx_is_unavailable() -> None:
    client, _redis, http = make()
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{BASE}{ORDER_PATH}").mock(
            return_value=httpx.Response(200, text="<html>cdn error</html>")
        )
        with pytest.raises(UpstreamUnavailable):
            await client.quote(JUP, USDC_MINT, 1)
    await http.aclose()


async def test_jupiter_live_calls_are_paced_to_one_a_second_and_cache_hits_do_not_wait() -> None:
    client, _redis, http = make()
    now = [1_000_000.0]
    client._limiter._clock = lambda: now[0]
    sleeps: list[float] = []

    async def fake_sleep(s: float) -> None:
        sleeps.append(s)
        now[0] += s  # time only moves when the client waits

    client._sleep = fake_sleep
    with respx.mock(assert_all_called=False) as router:
        route = router.get(f"{BASE}{ORDER_PATH}").mock(
            return_value=httpx.Response(200, json=fixture("quote_v2_order_jup"))
        )
        for amount in (1, 2, 3, 4):
            await client.quote(JUP, USDC_MINT, amount)
        assert route.call_count == 4
        # The first call goes straight out, each later one waits out the one-second gap.
        assert sleeps == [1.0, 1.0, 1.0]
        # Cache hits are not paced and make no call.
        for amount in (1, 2, 3, 4):
            await client.quote(JUP, USDC_MINT, amount)
        assert route.call_count == 4 and sleeps == [1.0, 1.0, 1.0]
    await http.aclose()


async def test_jupiter_pacer_refuses_when_the_queue_is_too_long() -> None:
    from app.jupiter.client import JupiterPacer

    redis = fakeredis.FakeAsyncRedis()
    pacer = JupiterPacer(redis, 1, max_wait_s=2.0, clock=lambda: 50.0)
    assert [await pacer.reserve() for _ in range(3)] == [0.0, 1.0, 2.0]
    with pytest.raises(UpstreamBudgetExceeded):
        await pacer.reserve()


async def test_jupiter_without_key_does_not_call() -> None:
    client, _redis, http = make(None)
    assert not client.available
    with respx.mock(assert_all_called=False) as router:
        with pytest.raises(UpstreamUnavailable):
            await client.quote(JUP, USDC_MINT, 1)
        assert router.calls.call_count == 0
    await http.aclose()


async def test_jupiter_stale_quote_keeps_original_time() -> None:
    client, _redis, http = make()
    now = [datetime(2026, 12, 4, 10, 0, 0, tzinfo=UTC)]
    client._clock = lambda: now[0]
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{BASE}{ORDER_PATH}").mock(
            side_effect=[
                httpx.Response(200, json=fixture("quote_v2_order_jup")),
                httpx.Response(500),
                httpx.Response(500),
            ]
        )
        first = await client.quote(JUP, USDC_MINT, 5)
        now[0] = datetime(2026, 12, 4, 10, 3, 0, tzinfo=UTC)  # past 60 s fresh, within 600 s
        second = await client.quote(JUP, USDC_MINT, 5)
    assert second.stale and second.as_of == first.as_of
    await http.aclose()
