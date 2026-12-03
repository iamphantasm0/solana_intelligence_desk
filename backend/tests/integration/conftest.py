import os
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool


def guard_test_database(url: str | None) -> None:
    """Refuse to run against anything but a throwaway ``*_test`` database (the migration test
    downgrades to base, which would wipe real data)."""
    if not url:
        return
    name = make_url(url).database or ""
    if not name.endswith("_test"):
        pytest.exit(
            f"refusing to run integration tests against non-test database '{name}'", returncode=2
        )


TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
guard_test_database(TEST_DATABASE_URL)
BACKEND_DIR = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="session")
def migrated_db() -> Iterator[str]:
    if not TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL not set")
    guard_test_database(TEST_DATABASE_URL)
    from app.config import get_settings

    os.environ["DATABASE_URL"] = TEST_DATABASE_URL
    os.environ.setdefault("COINGECKO_API_KEY", "test-key")
    get_settings.cache_clear()
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    command.upgrade(cfg, "head")
    yield TEST_DATABASE_URL


@pytest.fixture
async def session(migrated_db: str) -> AsyncIterator[AsyncSession]:
    """A session inside an outer transaction that is always rolled back, so tests leave no rows
    behind (commits inside the code under test only release savepoints). The tokens table is
    emptied inside that transaction so assertions never see real dev data."""
    engine = create_async_engine(migrated_db, poolclass=NullPool)
    async with engine.connect() as conn:
        trans = await conn.begin()
        await conn.execute(text("DELETE FROM tokens"))
        sess = AsyncSession(conn, join_transaction_mode="create_savepoint", expire_on_commit=False)
        try:
            yield sess
        finally:
            await sess.close()
            await trans.rollback()
    await engine.dispose()
