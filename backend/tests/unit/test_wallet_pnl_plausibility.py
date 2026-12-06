from typing import Any

from app.insights import rules
from app.services.wallets import _pnl

MINT_A = "A" * 32
MINT_B = "B" * 32
CAP = float(rules.PNL_PLAUSIBLE_MAX_USD)


def doc(
    realized: float, unrealized: float, stats: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    return {
        "data": {
            "attributes": {
                "total_realized_pnl_usd": str(realized),
                "total_unrealized_pnl_usd": str(unrealized),
                "token_stats": stats or [],
            }
        }
    }


def stat(mint: str, realized: float, unrealized: float) -> dict[str, Any]:
    return {
        "network": "solana",
        "address": mint,
        "realized_pnl_usd": str(realized),
        "unrealized_pnl_usd": str(unrealized),
    }


def test_totals_at_the_cap_are_shown() -> None:
    pnl = _pnl(doc(CAP, -CAP), [])
    assert pnl is not None
    assert pnl.total_realized_usd == CAP


def test_realized_just_above_the_cap_hides_pnl() -> None:
    assert _pnl(doc(CAP + 1, 0), []) is None


def test_negative_unrealized_above_the_cap_hides_pnl() -> None:
    assert _pnl(doc(0, -(CAP + 1)), []) is None


def test_production_case_is_hidden() -> None:
    assert _pnl(doc(165_000_000, 95_470_000_000), []) is None


def test_implausible_token_stat_is_dropped_but_totals_kept() -> None:
    stats = [stat(MINT_A, 100.0, 5.0), stat(MINT_B, 10.0, CAP + 1)]
    pnl = _pnl(doc(1000.0, 5.0, stats), [MINT_A, MINT_B])
    assert pnl is not None
    assert [t.mint for t in pnl.tokens] == [MINT_A]
