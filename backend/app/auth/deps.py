"""Route dependencies for the signed-in user (the ``sid`` session cookie)."""

from typing import Annotated

from fastapi import Depends, Request
from redis.asyncio import Redis

from app.api.errors import Unauthorized
from app.auth.sessions import SESSION_COOKIE, SessionUser, get_session_user
from app.redis import get_redis


async def optional_user(
    request: Request, redis: Annotated[Redis, Depends(get_redis)]
) -> SessionUser | None:
    """The signed-in user, or None when there is no valid session."""
    return await get_session_user(redis, request.cookies.get(SESSION_COOKIE))


async def current_user(
    user: Annotated[SessionUser | None, Depends(optional_user)],
) -> SessionUser:
    """The signed-in user; 401 ``unauthorized`` without a valid session."""
    if user is None:
        raise Unauthorized()
    return user


CurrentUser = Annotated[SessionUser, Depends(current_user)]
OptionalUser = Annotated[SessionUser | None, Depends(optional_user)]
