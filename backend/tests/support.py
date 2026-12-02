"""Shared test helpers: a real CoinGeckoClient over fakeredis + respx, synthetic mints."""

from typing import Any

import base58
import fakeredis
import httpx

from app.coingecko import BudgetGuard, CoinGeckoClient, build_client
from app.config import Settings

BASE = "https://pro-api.coingecko.com/api/v3"
WSOL = "So11111111111111111111111111111111111111112"


def make_settings(**kw: Any) -> Settings:
    return Settings(_env_file=None, COINGECKO_API_KEY="test-key", **kw)  # type: ignore[call-arg]


def mint(i: int) -> str:
    """A syntactically valid, unique Solana address."""
    return base58.b58encode(bytes([i // 256 + 1, i % 256]) + bytes(30)).decode()


def make_client(
    settings: Settings | None = None,
) -> tuple[CoinGeckoClient, fakeredis.FakeAsyncRedis, Settings, httpx.AsyncClient]:
    settings = settings or make_settings()
    redis = fakeredis.FakeAsyncRedis()
    http = httpx.AsyncClient()
    return build_client(settings, redis, http), redis, settings, http


def make_budget(redis: Any, settings: Settings) -> BudgetGuard:
    return BudgetGuard(redis, settings.CG_MONTHLY_BUDGET, settings.CG_SCHEDULED_MONTHLY_CAP)


def coins_list(n: int) -> list[dict[str, Any]]:
    """n synthetic Solana coins ('coin0'..) plus native solana and wrapped-solana."""
    rows: list[dict[str, Any]] = [
        {"id": f"coin{i}", "symbol": f"c{i}", "name": f"Coin {i}", "platforms": {"solana": mint(i)}}
        for i in range(n)
    ]
    rows.append({"id": "solana", "symbol": "sol", "name": "Solana", "platforms": {}})
    rows.append(
        {
            "id": "wrapped-solana",
            "symbol": "wsol",
            "name": "Wrapped SOL",
            "platforms": {"solana": WSOL},
        }
    )
    return rows


def market_row(cid: str, rank: int) -> dict[str, Any]:
    return {
        "id": cid,
        "symbol": cid[:3],
        "name": cid.title(),
        "image": f"https://img/{cid}.png",
        "current_price": 1.0,
        "market_cap": 1e9 - rank,
        "market_cap_rank": rank,
        "total_volume": 1e6,
        "price_change_percentage_24h_in_currency": 1.5,
        "price_change_percentage_7d_in_currency": -2.0,
    }
