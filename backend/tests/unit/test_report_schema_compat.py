"""Stored v1 and v2 payloads must keep validating (and round-trip) after the v3 schema."""

from typing import Any

from app.domain.schemas import REPORT_SCHEMA_VERSION, ReportPayload


def stored(version: int) -> dict[str, Any]:
    """A payload as the v1/v2 builders stored it: no evidence anywhere."""
    sections: list[dict[str, Any]] = [
        {
            "id": "market",
            "heading": "Market snapshot",
            "statements": [{"kind": "fact", "text": "Price is $1.00.", "refs": ["price_usd"]}],
            "table": None,
        },
        {
            "id": "liquidity",
            "heading": "Liquidity and pools",
            "statements": [],
            "table": {"columns": ["Pool", "DEX"], "rows": [["A / B", "raydium"]]},
        },
    ]
    if version == 2:
        sections.insert(
            0,
            {
                "id": "summary",
                "heading": "Summary",
                "statements": [{"kind": "analysis", "text": "Calm.", "refs": ["price_usd"]}],
            },
        )
    return {
        "schema_version": version,
        "title": "Jupiter (JUP) research report",
        "subject": {"mint": "JUP", "symbol": "JUP", "name": "Jupiter"},
        "generated_at": "2026-12-01T10:00:00Z",
        "data_as_of": "2026-12-01T09:50:00Z",
        "components_as_of": {"pools": "2026-12-01T09:50:00Z"},
        "methodology_version": "1.2",
        "sources": {"market": "CoinGecko"},
        "values": {"price_usd": 1.0},
        "sections": sections,
    }


def test_v2_payload_still_validates() -> None:
    p = ReportPayload.model_validate(stored(2))
    assert p.schema_version == 2 and p.evidence == []
    assert all(s.evidence == [] for sec in p.sections for s in sec.statements)


def test_v1_payload_still_validates() -> None:
    p = ReportPayload.model_validate(stored(1))
    assert p.schema_version == 1 and p.evidence == []


def test_current_version_is_3() -> None:
    assert REPORT_SCHEMA_VERSION == 3
