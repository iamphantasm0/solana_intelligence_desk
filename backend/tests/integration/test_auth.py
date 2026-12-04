"""SIWS sign-in over HTTP: nonce lifecycle, session cookie, logout and same-origin checks."""

import asyncio
import base64
import os
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

import fakeredis
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response
from nacl.signing import SigningKey
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.siws import SignInFields, create_sign_in_message_text
from app.config import get_settings
from app.db import get_session
from app.main import create_app
from app.models import User, Wallet
from app.redis import get_redis

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL not set"),
]

ALICE = SigningKey(bytes([1]) * 32)
ALICE_ADDRESS = "AKnL4NNf3DGWZJS6cPknBuEGnVsV4A4m5tgebLHaRSZ9"
BOB = SigningKey(bytes([2]) * 32)
NONCE = "/api/v1/auth/nonce"
VERIFY = "/api/v1/auth/verify"
LOGOUT = "/api/v1/auth/logout"
ME = "/api/v1/auth/me"


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def origin() -> dict[str, str]:
    return {"Origin": get_settings().PUBLIC_BASE_URL}


@dataclass
class AuthEnv:
    app: FastAPI
    http: AsyncClient
    redis: fakeredis.FakeAsyncRedis
    session: AsyncSession


def build_env(session: AsyncSession, redis: fakeredis.FakeAsyncRedis) -> tuple[FastAPI, Any]:
    app = create_app()

    async def _session() -> AsyncIterator[AsyncSession]:
        yield session

    async def _redis() -> Any:
        return redis

    app.dependency_overrides[get_session] = _session
    app.dependency_overrides[get_redis] = _redis
    # https, so the client's cookie jar keeps the Secure cookie like a browser would.
    client = AsyncClient(
        transport=ASGITransport(app=app), base_url="https://test", headers=origin()
    )
    return app, client


@pytest.fixture
async def env(session: AsyncSession) -> AsyncIterator[AuthEnv]:
    redis = fakeredis.FakeAsyncRedis()
    app, client = build_env(session, redis)
    async with client:
        yield AuthEnv(app, client, redis, session)


def sign(issued: dict[str, Any], key: SigningKey = ALICE) -> dict[str, Any]:
    """What a wallet returns for ``signIn(issued)``: the canonical text signed by ``key``."""
    message = create_sign_in_message_text(SignInFields.model_validate(issued)).encode()
    return {
        "account": {"address": ALICE_ADDRESS, "publicKey": b64(bytes(ALICE.verify_key))},
        "signedMessage": b64(message),
        "signature": b64(key.sign(message).signature),
    }


async def issue(env: AuthEnv) -> dict[str, Any]:
    r = await env.http.post(NONCE, json={"address": ALICE_ADDRESS})
    assert r.status_code == 200, r.text
    return dict(r.json())


async def verify(env: AuthEnv, nonce: str, output: dict[str, Any]) -> Response:
    return await env.http.post(VERIFY, json={"nonce": nonce, "output": output})


async def sign_in(env: AuthEnv) -> str:
    issued = await issue(env)
    r = await verify(env, issued["nonce"], sign(issued))
    assert r.status_code == 200, r.text
    return str(r.cookies["sid"])


async def test_nonce_issues_server_input(env: AuthEnv) -> None:
    s = get_settings()
    body = await issue(env)
    assert body["domain"] == s.PUBLIC_DOMAIN and body["uri"] == s.PUBLIC_BASE_URL
    assert body["address"] == ALICE_ADDRESS and body["version"] == "1"
    assert body["chainId"] == s.SIWS_CHAIN_ID
    assert len(body["nonce"]) == 16 and body["nonce"].isalnum()
    assert body["issuedAt"] < body["expirationTime"] and body["statement"]
    assert not {"notBefore", "requestId", "resources"} & set(body)
    ttl = await env.redis.ttl(f"siws:nonce:{body['nonce']}")
    assert 0 < ttl <= 300


async def test_nonce_rejects_invalid_address(env: AuthEnv) -> None:
    r = await env.http.post(NONCE, json={"address": "not-a-solana-address"})
    assert r.status_code == 422


async def test_nonce_unknown_rejected(env: AuthEnv) -> None:
    issued = await issue(env)
    await env.redis.delete(f"siws:nonce:{issued['nonce']}")  # expired
    r = await verify(env, issued["nonce"], sign(issued))
    assert r.status_code == 401 and r.json() == {"error": "nonce_unknown_or_expired"}
    r = await verify(env, "Q" * 16, sign(issued))
    assert r.status_code == 401 and r.json() == {"error": "nonce_unknown_or_expired"}


async def test_failed_verification_does_not_consume_nonce(env: AuthEnv) -> None:
    issued = await issue(env)
    r = await verify(env, issued["nonce"], sign(issued, key=BOB))
    assert r.status_code == 401 and r.json() == {"error": "invalid_signature"}
    assert await env.redis.exists(f"siws:nonce:{issued['nonce']}")
    r = await verify(env, issued["nonce"], sign(issued))
    assert r.status_code == 200, r.text
    assert not await env.redis.exists(f"siws:nonce:{issued['nonce']}")


async def test_impersonation_with_own_key_rejected(env: AuthEnv) -> None:
    """BOB signs ALICE's issued message with his own key and claims ALICE's address."""
    issued = await issue(env)
    message = create_sign_in_message_text(SignInFields.model_validate(issued)).encode()
    attack = {
        "account": {"address": ALICE_ADDRESS, "publicKey": b64(bytes(BOB.verify_key))},
        "signedMessage": b64(message),
        "signature": b64(BOB.sign(message).signature),
    }
    r = await verify(env, issued["nonce"], attack)
    assert r.status_code == 401 and r.json() == {"error": "address_mismatch"}
    assert "set-cookie" not in r.headers
    assert await env.redis.exists(f"siws:nonce:{issued['nonce']}")


async def test_replayed_nonce_rejected(env: AuthEnv) -> None:
    issued = await issue(env)
    output = sign(issued)
    assert (await verify(env, issued["nonce"], output)).status_code == 200
    r = await verify(env, issued["nonce"], output)
    assert r.status_code == 401 and r.json() == {"error": "nonce_unknown_or_expired"}


class RacingRedis(fakeredis.FakeAsyncRedis):
    """Holds every GETDEL until two requests reach it, so both have passed GET and
    verification before either consumes the nonce."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.barrier = asyncio.Barrier(2)

    async def getdel(self, name: Any) -> Any:  # type: ignore[override]
        async with asyncio.timeout(5):
            await self.barrier.wait()
        return await super().getdel(name)


async def test_concurrent_verify_only_one_succeeds(session: AsyncSession) -> None:
    redis = RacingRedis()
    app, client = build_env(session, redis)
    async with client:
        env = AuthEnv(app, client, redis, session)
        issued = await issue(env)
        output = sign(issued)
        a, b = await asyncio.gather(
            verify(env, issued["nonce"], output), verify(env, issued["nonce"], output)
        )
    statuses = sorted([a.status_code, b.status_code])
    assert statuses == [200, 401]
    loser = a if a.status_code == 401 else b
    assert loser.json() == {"error": "nonce_used"}
    assert "set-cookie" not in loser.headers


async def test_verify_success_sets_secure_cookie(env: AuthEnv) -> None:
    issued = await issue(env)
    r = await verify(env, issued["nonce"], sign(issued))
    assert r.status_code == 200 and r.json() == {"address": ALICE_ADDRESS}
    cookie = r.headers["set-cookie"]
    attrs = {part.strip().split("=")[0].lower() for part in cookie.split(";")}
    assert cookie.startswith("sid=")
    assert {"httponly", "secure", "samesite", "max-age", "path"} <= attrs
    assert "samesite=lax" in cookie.lower() and "max-age=604800" in cookie.lower()
    assert "path=/" in cookie.lower()
    assert r.headers["cache-control"] == "no-store"
    sid = r.cookies["sid"]
    assert len(sid) >= 43 and not await env.redis.exists(f"session:{sid}")  # stored hashed

    wallet = (
        await env.session.execute(select(Wallet).where(Wallet.address == ALICE_ADDRESS))
    ).scalar_one()
    assert (await env.session.get(User, wallet.user_id)) is not None

    me = await env.http.get(ME)
    assert me.status_code == 200 and me.json() == {"address": ALICE_ADDRESS}

    # Signing in again with the same wallet keeps the same user.
    env.http.cookies.clear()
    await sign_in(env)
    wallets = (
        (await env.session.execute(select(Wallet).where(Wallet.address == ALICE_ADDRESS)))
        .scalars()
        .all()
    )
    assert [w.user_id for w in wallets] == [wallet.user_id]


async def test_me_without_session_401(env: AuthEnv) -> None:
    r = await env.http.get(ME)
    assert r.status_code == 401 and r.json() == {"error": "unauthorized"}
    r = await env.http.get(
        ME, headers={"Cookie": "sid=forged-session-id-forged-session-id-abcdefgh"}
    )
    assert r.status_code == 401


async def test_logout_revokes_session(env: AuthEnv) -> None:
    sid = await sign_in(env)
    assert (await env.http.get(ME)).status_code == 200
    r = await env.http.post(LOGOUT)
    assert r.status_code == 204
    assert 'sid=""' in r.headers["set-cookie"] or "max-age=0" in r.headers["set-cookie"].lower()
    env.http.cookies.clear()
    # The old cookie no longer authenticates, even if the browser kept it.
    r = await env.http.get(ME, headers={"Cookie": f"sid={sid}"})
    assert r.status_code == 401
    assert [k async for k in env.redis.scan_iter("session:*")] == []


async def test_cross_origin_post_403(env: AuthEnv) -> None:
    issued = await issue(env)
    for headers in ({"Origin": "https://evil.example"}, {"Origin": "null"}):
        for path, body in (
            (NONCE, {"address": ALICE_ADDRESS}),
            (VERIFY, {"nonce": issued["nonce"], "output": sign(issued)}),
            (LOGOUT, None),
        ):
            r = await env.http.post(path, json=body, headers=headers)
            assert r.status_code == 403, path
            assert r.json() == {"error": "cross_origin"}
    # The refused verify did not consume the nonce.
    assert await env.redis.exists(f"siws:nonce:{issued['nonce']}")
