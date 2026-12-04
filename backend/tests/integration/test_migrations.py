import asyncio
import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import get_settings
from tests.integration.conftest import guard_test_database

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
guard_test_database(TEST_DATABASE_URL)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not TEST_DATABASE_URL, reason="TEST_DATABASE_URL not set"),
]

BACKEND_DIR = Path(__file__).resolve().parents[2]
TRGM_INDEXES = {"ix_tokens_symbol_trgm", "ix_tokens_name_trgm"}


async def _inspect(url: str) -> tuple[bool, set[str], bool]:
    engine = create_async_engine(url)
    try:
        async with engine.connect() as conn:
            table = (await conn.execute(text("SELECT to_regclass('public.tokens')"))).scalar()
            rows = await conn.execute(
                text("SELECT indexname FROM pg_indexes WHERE tablename='tokens'")
            )
            idx = {r[0] for r in rows}
            enum = (
                await conn.execute(text("SELECT 1 FROM pg_type WHERE typname = 'token_tracking'"))
            ).scalar()
        return table is not None, idx, enum is not None
    finally:
        await engine.dispose()


AUTH_TABLES = {"users", "wallets", "watchlist_items"}


async def _tables(url: str) -> set[str]:
    engine = create_async_engine(url)
    try:
        async with engine.connect() as conn:
            rows = await conn.execute(
                text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
            )
            return {r[0] for r in rows}
    finally:
        await engine.dispose()


def test_upgrade_downgrade_roundtrip(monkeypatch: pytest.MonkeyPatch) -> None:
    assert TEST_DATABASE_URL
    guard_test_database(TEST_DATABASE_URL)
    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)
    monkeypatch.setenv("COINGECKO_API_KEY", os.environ.get("COINGECKO_API_KEY", "test-key"))
    get_settings.cache_clear()
    monkeypatch.chdir(BACKEND_DIR)
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    try:
        command.upgrade(cfg, "head")
        table, idx, enum = asyncio.run(_inspect(TEST_DATABASE_URL))
        assert table and enum
        assert TRGM_INDEXES <= idx
        assert AUTH_TABLES <= asyncio.run(_tables(TEST_DATABASE_URL))

        command.downgrade(cfg, "base")
        table, idx, enum = asyncio.run(_inspect(TEST_DATABASE_URL))
        assert not table and not enum
        assert not (TRGM_INDEXES & idx)
        assert not (AUTH_TABLES & asyncio.run(_tables(TEST_DATABASE_URL)))

        command.upgrade(cfg, "head")
        table, idx, _ = asyncio.run(_inspect(TEST_DATABASE_URL))
        assert table and TRGM_INDEXES <= idx
    finally:
        get_settings.cache_clear()
