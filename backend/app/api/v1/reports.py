"""Research reports: created once from a fresh bundle, stored immutably, read back verbatim.
Reading a report never touches CoinGecko or the cache services."""

import hashlib
import re
import secrets
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel
from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_same_origin, valid_mint
from app.api.errors import ERROR_RESPONSES, NotFound, Unauthorized
from app.api.limits import REPORT_CREATE, client_ip, public_cache, rate_limited, read_rate_limit
from app.auth.deps import OptionalUser
from app.coingecko import CoinGeckoClient, UpstreamUnavailable, get_coingecko
from app.config import get_settings
from app.db import get_session
from app.domain.schemas import Page, ReportPayload, ReportSubject, ReportSummary, StoredReport
from app.jupiter import JupiterClient, get_jupiter
from app.models import Report
from app.redis import get_redis
from app.reports.builder import build_token_report
from app.services.bundle import collect_token_bundle, has_usable_data

SLUG_RE = re.compile(r"^[a-z0-9]{1,12}-\d{8}-[a-z2-7]{6}$")
_BASE32 = "abcdefghijklmnopqrstuvwxyz234567"
MAX_PER_PAGE = 50
SLUG_ATTEMPTS = 5

router = APIRouter(prefix="/api/v1/reports", tags=["reports"], responses=ERROR_RESPONSES)

Session = Annotated[AsyncSession, Depends(get_session)]
Mint = Annotated[str, Depends(valid_mint)]


class CreatedReport(BaseModel):
    slug: str


def make_slug(symbol: str, generated_at: datetime) -> str:
    """``{symbol}-{yyyymmdd}-{6 chars}``: symbol reduced to [a-z0-9] (max 12, else "token")."""
    base = re.sub(r"[^a-z0-9]", "", symbol.lower())[:12] or "token"
    rand = "".join(secrets.choice(_BASE32) for _ in range(6))
    return f"{base}-{generated_at.astimezone(UTC):%Y%m%d}-{rand}"


def hash_ip(ip: str) -> str:
    """sha256 of the IP with a server-side constant salt; the raw IP is never stored."""
    salt = f"sid:report-ip:{get_settings().PUBLIC_DOMAIN}"
    return hashlib.sha256(f"{salt}|{ip}".encode()).hexdigest()


async def valid_slug(slug: str) -> str:
    if not SLUG_RE.match(slug):
        raise NotFound(slug)  # malformed: 404 without touching the database
    return slug


@router.post(
    "/token/{mint}",
    status_code=201,
    response_model=CreatedReport,
    dependencies=[Depends(require_same_origin), Depends(rate_limited(REPORT_CREATE))],
)
async def create_token_report(
    request: Request,
    mint: Mint,
    redis: Annotated[Redis, Depends(get_redis)],
    session: Session,
    client: Annotated[CoinGeckoClient, Depends(get_coingecko)],
    jupiter: Annotated[JupiterClient, Depends(get_jupiter)],
    user: OptionalUser,
) -> CreatedReport:
    bundle = await collect_token_bundle(redis, session, client, jupiter, mint)
    generated_at = datetime.now(UTC)  # after the fetch, so data_as_of <= generated_at
    if not has_usable_data(bundle):
        raise UpstreamUnavailable("report")  # nothing usable: do not store an empty report
    payload = build_token_report(bundle, generated_at=generated_at)
    stored = payload.model_dump(mode="json")
    ip_hash = hash_ip(client_ip(request, get_settings()))
    for _ in range(SLUG_ATTEMPTS):
        slug = make_slug(payload.subject.symbol, generated_at)
        try:
            async with session.begin_nested():
                session.add(
                    Report(
                        slug=slug,
                        subject_mint=payload.subject.mint,
                        generated_at=payload.generated_at,
                        data_as_of=payload.data_as_of,
                        methodology_version=payload.methodology_version,
                        payload=stored,
                        created_ip_hash=ip_hash,
                        created_by=user.user_id if user else None,
                    )
                )
        except IntegrityError:
            continue  # slug collision: draw another
        await session.commit()
        return CreatedReport(slug=slug)
    raise UpstreamUnavailable("report_slug")  # practically unreachable (32^6 per day and symbol)


@router.get(
    "/{slug}",
    response_model=StoredReport,
    dependencies=[Depends(read_rate_limit), Depends(public_cache)],
)
async def get_report(slug: Annotated[str, Depends(valid_slug)], session: Session) -> StoredReport:
    row = (await session.execute(select(Report).where(Report.slug == slug))).scalar_one_or_none()
    if row is None:
        raise NotFound(slug)
    return StoredReport(slug=row.slug, payload=ReportPayload.model_validate(row.payload))


@router.get(
    "",
    response_model=Page[ReportSummary],
    dependencies=[Depends(read_rate_limit), Depends(public_cache)],
)
async def list_reports(
    session: Session,
    user: OptionalUser,
    response: Response,
    mine: Annotated[bool, Query(description="Only reports created by the signed-in user")] = False,
    page: Annotated[int, Query(ge=1)] = 1,
    per_page: Annotated[int, Query(ge=1, le=MAX_PER_PAGE)] = 20,
) -> Page[ReportSummary]:
    where = []
    if mine:
        if user is None:
            raise Unauthorized()
        where.append(Report.created_by == user.user_id)
        response.headers["Cache-Control"] = "private, no-store"  # per-user: never shared
    total = (
        await session.execute(select(func.count()).select_from(Report).where(*where))
    ).scalar_one()
    rows = await session.execute(
        select(
            Report.slug,
            Report.generated_at,
            Report.data_as_of,
            Report.payload["title"].as_string(),
            Report.payload["subject"],
        )
        .where(*where)
        .order_by(Report.generated_at.desc(), Report.id.desc())
        .limit(per_page)
        .offset((page - 1) * per_page)
    )
    items = [
        ReportSummary(
            slug=slug,
            title=title,
            subject=ReportSubject.model_validate(subject),
            generated_at=generated_at,
            data_as_of=data_as_of,
        )
        for slug, generated_at, data_as_of, title, subject in rows
    ]
    return Page[ReportSummary](items=items, page=page, per_page=per_page, total=total)
