"""arq worker entrypoint: ``arq app.worker.settings.WorkerSettings``."""

from typing import Any

import httpx
import structlog
from arq import cron
from arq.connections import RedisSettings

from app.coingecko import BudgetGuard, build_client
from app.config import get_settings
from app.db import dispose_engine, get_sessionmaker
from app.redis import close_redis, get_redis
from app.worker import jobs

log = structlog.get_logger(__name__)


def _every(step: int, offset: int = 0) -> set[int]:
    return set(range(offset, 60, step))


async def on_startup(ctx: dict[str, Any]) -> None:
    settings = get_settings()
    redis = await get_redis()
    http = httpx.AsyncClient(timeout=10.0)
    ctx["settings"] = settings
    ctx["http"] = http
    ctx["redis"] = redis
    ctx["sessionmaker"] = get_sessionmaker()
    ctx["client"] = build_client(settings, redis, http)
    ctx["budget"] = BudgetGuard(
        redis,
        settings.CG_MONTHLY_BUDGET,
        settings.CG_SCHEDULED_MONTHLY_CAP,
        settings.CG_INTERACTIVE_HOURLY_CAP,
    )
    if ctx.get("skip_startup_jobs"):  # run_job executes exactly the jobs it was asked for
        return
    try:
        async with ctx["sessionmaker"]() as session:
            empty = await jobs.tokens_table_empty(session)
        if empty:
            log.info("registry_empty_on_startup")
            await jobs.registry_job(ctx)
    except Exception as exc:  # never crash-loop the worker over the startup run
        log.error("startup_registry_failed", error=type(exc).__name__)
    try:
        async with ctx["sessionmaker"]() as session:
            no_baselines = await jobs.volume_baselines_empty(session)
        if no_baselines:
            log.info("baselines_empty_on_startup")
            await jobs.refresh_volume_baselines(ctx)
    except Exception as exc:  # fail-soft like the registry
        log.error("startup_baselines_failed", error=type(exc).__name__)


async def on_shutdown(ctx: dict[str, Any]) -> None:
    http: httpx.AsyncClient | None = ctx.get("http")
    if http is not None:
        await http.aclose()
    await close_redis()
    await dispose_engine()


class WorkerSettings:
    # Offsets keep dependent jobs ordered: watch set (:05/:35) before watch rows (:07/:37),
    # and nothing runs at :00 while the daily registry job does.
    cron_jobs = [
        cron(jobs.registry_job, name="refresh_token_registry", hour={0}, minute={0}, unique=True),
        cron(jobs.watch_set_job, name="refresh_watch_set", minute={5, 35}, unique=True),
        cron(
            jobs.refresh_core_market, name="refresh_core_market", minute=_every(5, 2), unique=True
        ),
        cron(
            jobs.refresh_core_onchain,
            name="refresh_core_onchain",
            minute=_every(10, 3),
            unique=True,
        ),
        cron(jobs.refresh_watch_rows, name="refresh_watch_rows", minute={7, 37}, unique=True),
        cron(
            jobs.refresh_volume_baselines,
            name="refresh_volume_baselines",
            hour={0},
            minute={30},
            unique=True,
        ),
        cron(jobs.evaluate_alerts, name="evaluate_alerts", minute={12, 42}, unique=True),
    ]
    on_startup = on_startup
    on_shutdown = on_shutdown
    redis_settings = RedisSettings.from_dsn(get_settings().REDIS_URL)
    max_jobs = 2
    job_timeout = 300
    keep_result = 0
