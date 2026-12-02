"""Single-pool detail and hourly OHLCV."""

from typing import Any

from app.coingecko import CoinGeckoClient
from app.domain.schemas import PoolDetail, Series, normalise_candles, normalise_pool


def _symbols(raw: dict[str, Any]) -> tuple[str | None, str | None]:
    """Base/quote symbols from ``included`` tokens, else from a "BASE / QUOTE" pool name."""
    by_id = {
        inc.get("id"): (inc.get("attributes") or {}).get("symbol")
        for inc in raw.get("included") or []
        if isinstance(inc, dict) and inc.get("type") == "token"
    }
    raw_data = raw.get("data")
    data: dict[str, Any] = raw_data if isinstance(raw_data, dict) else {}
    rel = data.get("relationships") or {}

    def sym(which: str) -> str | None:
        ref = (rel.get(which) or {}).get("data")
        found = by_id.get(ref.get("id")) if isinstance(ref, dict) else None
        return found if isinstance(found, str) and found else None

    base, quote = sym("base_token"), sym("quote_token")
    if base is None or quote is None:
        name = (data.get("attributes") or {}).get("name")
        parts = [p.strip() for p in name.split("/")] if isinstance(name, str) else []
        if len(parts) == 2 and all(parts):
            base, quote = base or parts[0], quote or parts[1]
    return base, quote


async def get_pool(client: CoinGeckoClient, address: str) -> PoolDetail:
    """Upstream 404 propagates as ``UpstreamBadRequest`` (mapped to 404 by the handlers)."""
    cached = await client.onchain_pool(address)
    raw = cached.data or {}
    data = raw.get("data")
    row = normalise_pool(data if isinstance(data, dict) else {})
    base, quote = _symbols(raw)
    return PoolDetail(
        **row.model_dump(),
        base_symbol=base,
        quote_symbol=quote,
        as_of=cached.as_of,
        stale=cached.stale,
    )


async def get_pool_ohlcv(client: CoinGeckoClient, address: str) -> Series:
    cached = await client.pool_ohlcv_hour(address)
    candles = (((cached.data or {}).get("data") or {}).get("attributes") or {}).get("ohlcv_list")
    prices, volumes = normalise_candles(candles)
    return Series(
        prices=prices,
        volumes=volumes,
        market_caps=None,
        source="onchain_pool_ohlcv",
        as_of=cached.as_of,
        stale=cached.stale,
    )
