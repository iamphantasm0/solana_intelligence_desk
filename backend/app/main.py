from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI

from app.api.errors import install_error_handlers
from app.api.v1 import (
    auth,
    health,
    overview,
    pools,
    reports,
    search,
    tokens,
    wallets,
    watchlist,
)
from app.db import dispose_engine
from app.redis import close_redis


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.http = httpx.AsyncClient(timeout=10.0)
    try:
        yield
    finally:
        await app.state.http.aclose()
    await close_redis()
    await dispose_engine()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Solana Intelligence Desk API",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    install_error_handlers(app)
    app.include_router(health.router)
    app.include_router(overview.router)
    app.include_router(tokens.router)
    app.include_router(wallets.router)
    app.include_router(pools.router)
    app.include_router(search.router)
    app.include_router(reports.router)
    app.include_router(auth.router)
    app.include_router(watchlist.router)
    return app


app = create_app()
