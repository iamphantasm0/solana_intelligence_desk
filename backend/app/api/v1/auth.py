"""Sign-In With Solana: issue a server-held input, verify the wallet's signed output, and keep
the session in an HttpOnly ``sid`` cookie.

Nonce lifecycle: ``GET`` the stored input, verify and check policy, and only on success consume
the nonce atomically with ``GETDEL``. A nil ``GETDEL`` means a concurrent request already
consumed it (``nonce_used``). Failed attempts leave the nonce in place; they are bounded by the
``AUTH`` limit and the 300 s TTL. Signatures, cookies and session ids are never logged."""

import secrets
import string
from datetime import UTC, datetime, timedelta
from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic.alias_generators import to_camel
from redis.asyncio import Redis
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_same_origin
from app.api.errors import ErrorBody, SignInFailed
from app.api.limits import AUTH, rate_limited, read_rate_limit
from app.auth.deps import CurrentUser
from app.auth.policy import SIWS_VERSION, check_policy
from app.auth.sessions import SESSION_COOKIE, create_session, revoke_session
from app.auth.siws import SignInInput, SignInOutput, verify_sign_in
from app.config import get_settings
from app.db import get_session
from app.domain.schemas import is_solana_address
from app.models import User, Wallet
from app.redis import get_redis

log = structlog.get_logger(__name__)

NONCE_TTL_S = 300
NONCE_LEN = 16
_NONCE_ALPHABET = string.ascii_letters + string.digits
STATEMENT = (
    "Sign in to Solana Intelligence Desk. This proves you own this wallet; "
    "it sends no transaction and costs no fees."
)

AUTH_RESPONSES: dict[int | str, dict[str, object]] = {
    401: {"model": ErrorBody, "description": "Sign-in refused or no valid session"},
    403: {"model": ErrorBody, "description": "Cross-origin request refused"},
    429: {"model": ErrorBody, "description": "Rate limited; see Retry-After"},
}

router = APIRouter(prefix="/api/v1/auth", tags=["auth"], responses=AUTH_RESPONSES)

Session = Annotated[AsyncSession, Depends(get_session)]
RedisDep = Annotated[Redis, Depends(get_redis)]


class NonceRequest(BaseModel):
    address: str = Field(max_length=64)

    @field_validator("address")
    @classmethod
    def _solana_address(cls, v: str) -> str:
        if not is_solana_address(v):
            raise ValueError("invalid Solana address")
        return v


class IssuedSignInInput(BaseModel):
    """The ``SolanaSignInInput`` the server issues: always exactly these fields, so the wallet
    (or the ``signMessage`` fallback) signs a message the server can rebuild byte for byte."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    domain: str
    address: str
    statement: str
    uri: str
    version: str
    chain_id: str
    nonce: str
    issued_at: str
    expiration_time: str


class VerifyRequest(BaseModel):
    nonce: str = Field(pattern=r"^[A-Za-z0-9]{16}$")
    output: SignInOutput


class SignedInUser(BaseModel):
    address: str


def _nonce_key(nonce: str) -> str:
    return f"siws:nonce:{nonce}"


def _iso(ts: datetime) -> str:
    """JavaScript ``Date.toISOString()`` form, e.g. 2026-12-04T12:00:00.000Z."""
    return ts.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


@router.post(
    "/nonce",
    response_model=IssuedSignInInput,
    dependencies=[Depends(require_same_origin), Depends(rate_limited(AUTH))],
)
async def create_nonce(
    body: NonceRequest, redis: RedisDep, response: Response
) -> IssuedSignInInput:
    """The exact ``SolanaSignInInput`` the wallet must sign; stored server-side for 300 s."""
    s = get_settings()
    now = datetime.now(UTC)
    while True:
        nonce = "".join(secrets.choice(_NONCE_ALPHABET) for _ in range(NONCE_LEN))
        issued = IssuedSignInInput(
            domain=s.PUBLIC_DOMAIN,
            address=body.address,
            statement=STATEMENT,
            uri=s.PUBLIC_BASE_URL,
            version=SIWS_VERSION,
            chain_id=s.SIWS_CHAIN_ID,
            nonce=nonce,
            issued_at=_iso(now),
            expiration_time=_iso(now + timedelta(seconds=NONCE_TTL_S)),
        )
        stored = SignInInput.model_validate(issued.model_dump())
        payload = stored.model_dump_json(by_alias=True, exclude_none=True)
        if await redis.set(_nonce_key(nonce), payload, ex=NONCE_TTL_S, nx=True):
            break
    response.headers["Cache-Control"] = "no-store"
    return issued


async def _user_for_wallet(session: AsyncSession, address: str, now: datetime) -> int:
    """The wallet's user, creating both on first sign-in."""
    found = await session.execute(select(Wallet.user_id).where(Wallet.address == address))
    user_id = found.scalar_one_or_none()
    if user_id is None:
        user = User()
        session.add(user)
        await session.flush()
        await session.execute(
            pg_insert(Wallet)
            .values(address=address, user_id=user.id, last_sign_in_at=now)
            .on_conflict_do_nothing(index_elements=[Wallet.address])
        )
        # A concurrent first sign-in may have won the insert: read back the owner.
        found = await session.execute(select(Wallet.user_id).where(Wallet.address == address))
        user_id = found.scalar_one()
    else:
        await session.execute(
            update(Wallet).where(Wallet.address == address).values(last_sign_in_at=now)
        )
    await session.commit()
    return user_id


@router.post(
    "/verify",
    response_model=SignedInUser,
    dependencies=[Depends(require_same_origin), Depends(rate_limited(AUTH))],
)
async def verify(
    body: VerifyRequest,
    request: Request,
    response: Response,
    redis: RedisDep,
    session: Session,
) -> SignedInUser:
    """Verify a ``solana:signIn`` (or ``signMessage`` fallback) output against the stored input
    and start a session. Refusals are 401 with a stable ``error`` code."""
    key = _nonce_key(body.nonce)
    raw = await redis.get(key)
    if raw is None:
        raise SignInFailed("nonce_unknown_or_expired")
    stored = SignInInput.model_validate_json(raw)
    if stored.nonce != body.nonce:
        raise SignInFailed("nonce_unknown_or_expired")

    result = verify_sign_in(stored, body.output)
    if not result.ok or result.parsed is None:
        log.info("siws_verify_refused", code=result.code)
        raise SignInFailed(result.code or "invalid_signature")
    now = datetime.now(UTC)
    policy = check_policy(stored, result.parsed, now)
    if not policy.ok:
        log.info("siws_policy_refused", code=policy.code)
        raise SignInFailed(policy.code or "policy")

    if await redis.getdel(key) is None:  # a concurrent request consumed it first
        raise SignInFailed("nonce_used")

    address = result.parsed.address
    user_id = await _user_for_wallet(session, address, now)
    s = get_settings()
    await revoke_session(redis, request.cookies.get(SESSION_COOKIE))  # no session fixation
    sid = await create_session(redis, user_id=user_id, address=address, ttl_s=s.SESSION_TTL_SECONDS)
    response.set_cookie(
        SESSION_COOKIE,
        sid,
        max_age=s.SESSION_TTL_SECONDS,
        path="/",
        secure=True,
        httponly=True,
        samesite="lax",
    )
    response.headers["Cache-Control"] = "no-store"
    log.info("siws_signed_in", user_id=user_id)
    return SignedInUser(address=address)


@router.post(
    "/logout",
    status_code=204,
    response_class=Response,
    dependencies=[Depends(require_same_origin), Depends(rate_limited(AUTH))],
)
async def logout(request: Request, redis: RedisDep) -> Response:
    """Revoke the session server-side and clear the cookie. Idempotent."""
    await revoke_session(redis, request.cookies.get(SESSION_COOKIE))
    response = Response(status_code=204)
    response.delete_cookie(SESSION_COOKIE, path="/", secure=True, httponly=True, samesite="lax")
    return response


@router.get("/me", response_model=SignedInUser, dependencies=[Depends(read_rate_limit)])
async def me(user: CurrentUser, response: Response) -> SignedInUser:
    """The signed-in wallet; 401 ``unauthorized`` without a valid session."""
    response.headers["Cache-Control"] = "no-store"
    return SignedInUser(address=user.address)
