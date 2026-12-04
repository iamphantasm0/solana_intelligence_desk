from typing import Any

import fakeredis
from fastapi import APIRouter, Depends, FastAPI
from httpx import ASGITransport, AsyncClient
from starlette.requests import Request

from app.api.errors import install_error_handlers
from app.api.limits import (
    AUTH,
    READ,
    REPORT_CREATE,
    UPSTREAM_MISS,
    RateLimit,
    client_ip,
    rate_limited,
)
from app.coingecko import (
    ClientUpstreamQuotaExceeded,
    UpstreamBadRequest,
    UpstreamBudgetExceeded,
    UpstreamUnavailable,
)
from app.main import create_app
from app.redis import get_redis
from tests.support import make_settings


def make_request(host: str | None, headers: dict[str, str] | None = None) -> Request:
    scope: dict[str, Any] = {
        "type": "http",
        "headers": [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()],
        "client": (host, 1234) if host else None,
    }
    return Request(scope)


def test_canonical_limits() -> None:
    assert (READ.limit, READ.window_s, READ.key) == (120, 60, "ip")
    assert (UPSTREAM_MISS.name, UPSTREAM_MISS.limit, UPSTREAM_MISS.window_s) == (
        "upstream_miss",
        20,
        60,
    )
    assert (AUTH.limit, AUTH.window_s, AUTH.key) == (10, 60, "ip")
    assert (REPORT_CREATE.limit, REPORT_CREATE.window_s, REPORT_CREATE.key) == (
        5,
        3600,
        "user_or_ip",
    )


def test_client_ip_ignores_header_from_untrusted_peer() -> None:
    s = make_settings()
    req = make_request("203.0.113.9", {"x-forwarded-for": "1.2.3.4"})
    assert client_ip(req, s) == "203.0.113.9"


def test_client_ip_uses_header_from_trusted_proxy() -> None:
    s = make_settings()
    for peer in ("127.0.0.1", "172.18.0.5", "::1"):
        req = make_request(peer, {"x-forwarded-for": "198.51.100.7, 10.0.0.1"})
        assert client_ip(req, s) == "198.51.100.7"
    # absent or invalid header falls back to the peer
    assert client_ip(make_request("172.18.0.5"), s) == "172.18.0.5"
    bad = make_request("172.18.0.5", {"x-forwarded-for": "not-an-ip"})
    assert client_ip(bad, s) == "172.18.0.5"
    assert client_ip(make_request(None), s) == "unknown"


def test_client_ip_uses_header_only_from_trusted_peer() -> None:
    s = make_settings()
    spoof = {"x-forwarded-for": "1.2.3.4"}
    assert client_ip(make_request("203.0.113.9", spoof), s) == "203.0.113.9"
    assert client_ip(make_request("198.51.100.1", spoof), s) == "198.51.100.1"
    # trusted peer (Caddy, or the web container): the first value wins
    assert client_ip(make_request("172.18.0.5", spoof), s) == "1.2.3.4"
    two = {"x-forwarded-for": "198.51.100.7, 10.0.0.1"}
    assert client_ip(make_request("127.0.0.1", two), s) == "198.51.100.7"
    assert client_ip(make_request("172.18.0.5", {"x-forwarded-for": "junk, 1.2.3.4"}), s) == (
        "172.18.0.5"
    )


def _limited_app(rl: RateLimit) -> tuple[FastAPI, fakeredis.FakeAsyncRedis]:
    redis = fakeredis.FakeAsyncRedis()
    app = FastAPI()
    install_error_handlers(app)
    router = APIRouter(dependencies=[Depends(rate_limited(rl))])

    @router.get("/x")
    async def x() -> dict[str, bool]:
        return {"ok": True}

    app.include_router(router)

    async def _redis() -> Any:
        return redis

    app.dependency_overrides[get_redis] = _redis
    return app, redis


async def test_rate_limited_counts_per_ip_and_window() -> None:
    app, redis = _limited_app(RateLimit("t", 2, 60, "ip"))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        assert (await c.get("/x")).status_code == 200
        assert (await c.get("/x")).status_code == 200
        r = await c.get("/x")
    assert r.status_code == 429
    assert r.json() == {"error": "rate_limited"}
    assert 1 <= int(r.headers["retry-after"]) <= 60
    keys = [k.decode() async for k in redis.scan_iter("rl:t:*")]
    assert len(keys) == 1 and keys[0].startswith("rl:t:")
    assert await redis.ttl(keys[0]) > 0


async def test_unhandled_exception_is_500_without_detail() -> None:
    app = create_app()
    router = APIRouter()

    @router.get("/boom")
    async def boom() -> None:
        raise RuntimeError("secret-internal-detail test-key")

    app.include_router(router)
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        r = await c.get("/boom")
    assert r.status_code == 500
    assert r.json() == {"error": "internal_error"}
    assert "secret" not in r.text


async def test_upstream_exception_mapping() -> None:
    app = create_app()
    router = APIRouter()
    excs: dict[str, Exception] = {
        "unavailable": UpstreamUnavailable("ep"),
        "budget": UpstreamBudgetExceeded("x"),
        "nf": UpstreamBadRequest("ep", 404),
        "bad": UpstreamBadRequest("ep", 400),
        "quota": ClientUpstreamQuotaExceeded(17),
    }

    @router.get("/e/{name}")
    async def e(name: str) -> None:
        raise excs[name]

    app.include_router(router)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        got = {n: await c.get(f"/e/{n}") for n in excs}
    assert (got["unavailable"].status_code, got["unavailable"].json()) == (
        503,
        {"error": "upstream_unavailable"},
    )
    assert (got["budget"].status_code, got["budget"].json()) == (
        503,
        {"error": "upstream_unavailable"},
    )
    assert (got["quota"].status_code, got["quota"].json()) == (429, {"error": "rate_limited"})
    assert got["quota"].headers["retry-after"] == "17"
    assert (got["nf"].status_code, got["nf"].json()) == (404, {"error": "not_found"})
    assert (got["bad"].status_code, got["bad"].json()) == (502, {"error": "upstream_error"})


async def test_user_or_ip_keys_on_session_user() -> None:
    from app.auth.sessions import create_session

    app, redis = _limited_app(RateLimit("u", 1, 60, "user_or_ip"))
    alice = await create_session(redis, user_id=7, address="alice", ttl_s=60)
    bob = await create_session(redis, user_id=8, address="bob", ttl_s=60)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="https://test") as c:
        # A signed-in request is charged to the user AND to the IP ceiling.
        assert (await c.get("/x", headers={"Cookie": f"sid={alice}"})).status_code == 200
        # Same IP: the shared IP bucket (limit 1) is already spent, so bob is refused too.
        assert (await c.get("/x", headers={"Cookie": f"sid={bob}"})).status_code == 429
        assert (await c.get("/x")).status_code == 429
    keys = sorted([k.decode().rsplit(":", 1)[0] async for k in redis.scan_iter("rl:u:*")])
    assert keys == ["rl:u:127.0.0.1", "rl:u:user:7"]


async def test_sessions_on_one_ip_cannot_exceed_the_per_ip_report_limit() -> None:
    from app.auth.sessions import create_session

    app, redis = _limited_app(REPORT_CREATE)
    sessions = [
        await create_session(redis, user_id=100 + i, address=f"w{i}", ttl_s=60) for i in range(12)
    ]
    codes = []
    async with AsyncClient(transport=ASGITransport(app=app), base_url="https://test") as c:
        for sid in sessions:  # a fresh throwaway wallet each request, one IP
            codes.append((await c.get("/x", headers={"Cookie": f"sid={sid}"})).status_code)
        # Anonymous callers on the same IP share the same ceiling.
        codes.append((await c.get("/x")).status_code)
    assert codes.count(200) == REPORT_CREATE.limit
    assert all(code == 429 for code in codes[REPORT_CREATE.limit :])


async def test_ip_limits_ignore_the_session() -> None:
    from app.auth.sessions import create_session

    app, redis = _limited_app(RateLimit("i", 1, 60, "ip"))
    alice = await create_session(redis, user_id=7, address="alice", ttl_s=60)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="https://test") as c:
        assert (await c.get("/x", headers={"Cookie": f"sid={alice}"})).status_code == 200
        assert (await c.get("/x")).status_code == 429
