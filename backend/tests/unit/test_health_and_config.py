from collections.abc import AsyncIterator
from typing import Any

import fakeredis
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from app.config import Settings
from app.db import get_session
from app.main import create_app
from app.redis import get_redis

RAW_KEY = "cg-super-secret-key-123"
DB_ERR = "db-secret-detail-xyz"
REDIS_ERR = "redis-secret-detail-abc"


def make_settings(**kw: Any) -> Settings:
    return Settings(_env_file=None, COINGECKO_API_KEY=RAW_KEY, **kw)  # type: ignore[call-arg]


class FakeSession:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail

    async def execute(self, *_: Any, **__: Any) -> None:
        if self.fail:
            raise RuntimeError(DB_ERR)


class BrokenRedis:
    async def ping(self) -> bool:
        raise ConnectionError(REDIS_ERR)


def build(session: Any, redis: Any) -> FastAPI:
    app = create_app()

    async def _session() -> AsyncIterator[Any]:
        if isinstance(session, Exception):
            raise session
        yield session

    async def _redis() -> Any:
        if isinstance(redis, Exception):
            raise redis
        return redis

    app.dependency_overrides[get_session] = _session
    app.dependency_overrides[get_redis] = _redis
    return app


def client(app: FastAPI) -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def test_api_key_is_secret() -> None:
    s = make_settings()
    assert RAW_KEY not in repr(s)
    assert RAW_KEY not in str(s.COINGECKO_API_KEY)
    assert RAW_KEY not in s.model_dump_json()
    assert s.COINGECKO_API_KEY.get_secret_value() == RAW_KEY


def test_invalid_siws_chain_id_rejected() -> None:
    with pytest.raises(ValidationError):
        make_settings(SIWS_CHAIN_ID="ethereum")
    assert make_settings(SIWS_CHAIN_ID="solana:devnet").SIWS_CHAIN_ID == "solana:devnet"


async def test_live_ok_without_dependencies() -> None:
    app = build(RuntimeError("no db"), RuntimeError("no redis"))
    async with client(app) as c:
        r = await c.get("/api/v1/health/live")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


async def test_ready_reports_db_and_redis() -> None:
    app = build(FakeSession(), fakeredis.FakeAsyncRedis())
    async with client(app) as c:
        r = await c.get("/api/v1/health/ready")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "checks": {"postgres": "ok", "redis": "ok"}}


async def test_ready_503_when_redis_down() -> None:
    app = build(FakeSession(), BrokenRedis())
    async with client(app) as c:
        r = await c.get("/api/v1/health/ready")
    assert r.status_code == 503
    body = r.json()
    assert body["status"] == "error"
    assert body["checks"] == {"postgres": "ok", "redis": "error"}
    assert REDIS_ERR not in r.text


async def test_ready_503_when_db_down() -> None:
    app = build(FakeSession(fail=True), fakeredis.FakeAsyncRedis())
    async with client(app) as c:
        r = await c.get("/api/v1/health/ready")
    assert r.status_code == 503
    assert r.json()["checks"] == {"postgres": "error", "redis": "ok"}
    assert DB_ERR not in r.text


def test_client_ip_settings_defaults_and_env_parsing(monkeypatch: pytest.MonkeyPatch) -> None:
    s = make_settings()
    assert s.CLIENT_IP_HEADER == "x-forwarded-for"
    assert s.TRUSTED_PROXY_HOSTS == ["127.0.0.1", "::1", "172.16.0.0/12"]
    monkeypatch.setenv("CLIENT_IP_HEADER", "cf-connecting-ip")
    monkeypatch.setenv("TRUSTED_PROXY_HOSTS", '["10.0.0.1", "172.18.0.0/16"]')
    s2 = make_settings()
    assert s2.CLIENT_IP_HEADER == "cf-connecting-ip"
    assert s2.TRUSTED_PROXY_HOSTS == ["10.0.0.1", "172.18.0.0/16"]
