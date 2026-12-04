import httpx
import respx

from app.coingecko import POLICIES
from tests.support import BASE, make_client

OC = f"{BASE}/onchain/networks/solana"
MINT = "HZ1JovNiVvGrGNiiYvEozEVgZ58xaU3RKwX8eACQBCt3"
WALLET = "HYe4vSaEGqQKnDrxWDrk3o5H2gznv7qtij5G6NNG8WHd"


async def test_token_top_traders() -> None:
    client, _, _, http = make_client()
    with respx.mock(assert_all_called=True) as m:
        r = m.get(f"{OC}/tokens/{MINT}/top_traders").respond(200, json={"data": {}})
        await client.token_top_traders(MINT)
    params = r.calls.last.request.url.params
    assert params["traders"] == "20"
    assert "sort" not in params
    assert params["include_address_label"] == "true"
    with respx.mock(assert_all_called=True) as m:
        r = m.get(f"{OC}/tokens/{MINT}/top_traders").respond(200, json={"data": {}})
        await client.token_top_traders(MINT, sort="total_buy_usd_desc", limit=5)
    assert r.calls.last.request.url.params["sort"] == "total_buy_usd_desc"
    await http.aclose()


async def test_token_top_holders() -> None:
    client, _, _, http = make_client()
    with respx.mock(assert_all_called=True) as m:
        r = m.get(f"{OC}/tokens/{MINT}/top_holders").respond(200, json={"data": {}})
        await client.token_top_holders(MINT, limit=10)
    params = r.calls.last.request.url.params
    assert params["holders"] == "10"
    assert params["include_pnl_details"] == "true"
    await http.aclose()


async def test_wallet_trades_with_and_without_token() -> None:
    client, _, _, http = make_client()
    with respx.mock(assert_all_called=True) as m:
        r = m.get(f"{OC}/wallets/{WALLET}/trades").respond(200, json={"data": []})
        await client.wallet_trades(WALLET)
        assert "token" not in r.calls.last.request.url.params
        await client.wallet_trades(WALLET, token=MINT)
    assert r.calls.last.request.url.params["token"] == MINT
    await http.aclose()


async def test_wallet_pnl_path_has_no_network_segment() -> None:
    client, _, _, http = make_client()
    with respx.mock(assert_all_called=True) as m:
        r = m.get(f"{BASE}/onchain/wallets/{WALLET}/pnl").respond(200, json={"data": {}})
        await client.wallet_pnl(WALLET)
    assert r.calls.last.request.url.params["networks"] == "solana"
    await http.aclose()


async def test_pool_composition_is_separate_from_onchain_pool() -> None:
    client, _, _, http = make_client()
    with respx.mock(assert_all_called=True) as m:
        r = m.get(f"{OC}/pools/P1").mock(return_value=httpx.Response(200, json={"data": {}}))
        await client.onchain_pool_composition("P1")
    params = r.calls.last.request.url.params
    assert params["include"] == "dex"
    assert params["include_composition"] == "true"
    await http.aclose()


def test_policies_exist() -> None:
    for name in (
        "token_top_traders",
        "token_top_holders",
        "wallet_trades",
        "wallet_pnl",
        "onchain_pool_composition",
    ):
        assert name in POLICIES
