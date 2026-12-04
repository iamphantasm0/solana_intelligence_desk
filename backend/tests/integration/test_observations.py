import os
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.metrics import METHODOLOGY_VERSION
from app.intelligence.observations import record_observation
from app.models.observation import Observation

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL not set"),
]


async def test_record_observation_inserts_row(session: AsyncSession) -> None:
    oid = await record_observation(
        session,
        subject_type="token",
        subject_id="MintA",
        kind="token.wallet_concentration",
        value=Decimal("0.62"),
        window="trades",
        source="coingecko",
        evidence={"wallets": [{"address": "W1"}]},
    )
    row = await session.get(Observation, oid)
    assert row is not None
    assert (row.subject_type, row.subject_id, row.kind) == (
        "token",
        "MintA",
        "token.wallet_concentration",
    )
    assert row.value == Decimal("0.62")
    assert row.window == "trades"
    assert row.source == "coingecko"
    assert row.methodology_version == METHODOLOGY_VERSION
    assert row.observed_at is not None
    assert row.evidence == {"wallets": [{"address": "W1"}]}


async def test_observations_are_append_only(session: AsyncSession) -> None:
    from app.intelligence.tags import classify_wallet
    from tests.unit.test_tags import NOW, trade

    tags = classify_wallet([trade(1, usd=600), trade(2, usd=600)], now=NOW, pool_created={})
    assert [t.tag for t in tags] == ["accumulator"]

    async def write() -> int:
        t = tags[0]
        return await record_observation(
            session,
            subject_type="wallet",
            subject_id="Wallet1",
            kind=f"wallet.tag.{t.tag}",
            value=Decimal(t.evidence_count),
            window=t.window,
            source="coingecko",
            evidence={
                "tx_hashes": t.evidence,
                "evidence_count": t.evidence_count,
                "mint": t.subject_mint,
            },
        )

    first_id = await write()
    first = await session.get(Observation, first_id)
    assert first is not None
    before = (first.observed_at, first.value, first.evidence, first.methodology_version)
    second_id = await write()
    assert second_id != first_id
    rows = (
        (await session.execute(select(Observation).where(Observation.subject_id == "Wallet1")))
        .scalars()
        .all()
    )
    assert len(rows) == 2
    await session.refresh(first)
    assert (first.observed_at, first.value, first.evidence, first.methodology_version) == before
    assert first.kind == "wallet.tag.accumulator" and first.methodology_version == "1.3"
