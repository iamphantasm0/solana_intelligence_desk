"""Server-side sessions in Redis, referenced by the opaque ``sid`` cookie.

The key is ``session:<sha256(sid)>``, so a Redis dump does not contain usable cookie values.
Never log session ids or cookies."""

import hashlib
import json
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime

import structlog
from fastapi import Request
from redis.asyncio import Redis

log = structlog.get_logger(__name__)

SESSION_COOKIE = "sid"
_SID_RE = re.compile(r"[A-Za-z0-9_-]{43}")  # secrets.token_urlsafe(32)


@dataclass(frozen=True)
class SessionUser:
    user_id: int
    address: str


def _key(sid: str) -> str:
    return "session:" + hashlib.sha256(sid.encode()).hexdigest()


def valid_sid(sid: str | None) -> bool:
    return sid is not None and _SID_RE.fullmatch(sid) is not None


async def create_session(redis: Redis, *, user_id: int, address: str, ttl_s: int) -> str:
    """Store a new session and return its id (the cookie value)."""
    sid = secrets.token_urlsafe(32)
    data = {"user_id": user_id, "address": address, "created_at": datetime.now(UTC).isoformat()}
    await redis.set(_key(sid), json.dumps(data), ex=ttl_s)
    return sid


async def get_session_user(redis: Redis, sid: str | None) -> SessionUser | None:
    if not valid_sid(sid):
        return None
    assert sid is not None
    raw = await redis.get(_key(sid))
    if raw is None:
        return None
    try:
        data = json.loads(raw)
        return SessionUser(user_id=int(data["user_id"]), address=str(data["address"]))
    except (ValueError, KeyError, TypeError):
        return None


async def revoke_session(redis: Redis, sid: str | None) -> None:
    if valid_sid(sid):
        assert sid is not None
        await redis.delete(_key(sid))


async def session_user_from_request(request: Request, redis: Redis) -> SessionUser | None:
    """The signed-in user for this request, or None. Fails open (None) when Redis errors, so
    callers that only want to know "is someone signed in" keep working."""
    try:
        return await get_session_user(redis, request.cookies.get(SESSION_COOKIE))
    except Exception as exc:
        log.warning("session_lookup_failed", error=type(exc).__name__)
        return None
