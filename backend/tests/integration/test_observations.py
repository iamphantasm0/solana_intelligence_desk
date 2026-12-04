import os
from decimal import Decimal

import pytest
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
