"""Market-depth sentences: how far a sale of a standard size would move the price. Pure.

They describe a market ("selling $10K at once would move the price about 12.6%"), never a
person's position, and offer no view on whether to trade. Numbers come from a constant-product
model of the largest supported pool and from Jupiter's quote.
"""

from app.domain.schemas import DepthPool, DepthRow, Statement
from app.insights import rules as r
from app.reports.narrative import fmt_pct

HEADLINE_USD = 10_000.0  # the size the sentences talk about unless the reader picked another
ROUTE_BETTER_PTS = 0.5  # the route's impact is at least this many points below the model's
ROUTE_WORSE_PTS = 0.5  # ... or this many above; between the two, "about the same"


def fmt_size(usd: float) -> str:
    """$100, $1K, $10K, $50K, $1.5M (no cents, short)."""
    if usd >= 1_000_000:
        v, suffix = usd / 1_000_000, "M"
    elif usd >= 1_000:
        v, suffix = usd / 1_000, "K"
    else:
        v, suffix = usd, ""
    text = f"{v:,.1f}".rstrip("0").rstrip(".")
    return f"${text}{suffix}"


def _pct(v: float) -> str:
    return fmt_pct(max(v, 0.0))


def depth_read(
    rows: list[DepthRow], pool: DepthPool | None, headline_usd: float = HEADLINE_USD
) -> list[Statement]:
    """Up to two sentences about the headline size; empty when neither method has a number."""
    row = next((x for x in rows if x.size_usd == headline_usd), None)
    if row is None:
        return []
    size = fmt_size(row.size_usd)
    amm = row.amm.impact_pct if row.amm.status == "ok" else None
    route = row.route.impact_pct if row.route.status in ("ok", "stale") else None
    hops = row.route.hops or 0
    via = f"across {hops} {r.plural(hops, 'pool', 'pools')}" if hops else ""
    out: list[Statement] = []
    if amm is not None:
        dex = (r.dex_name(pool.dex) if pool else None) or "constant-product"
        out.append(
            Statement(
                kind="fact",
                text=f"Selling {size} at once would move the price about {_pct(amm)} in the "
                f"largest {dex} pool.",
            )
        )
    if route is not None:
        if amm is None:
            text = (
                f"Jupiter's route {via} would return about {_pct(route)} less than the "
                f"market value of {size}."
            )
            out.append(Statement(kind="fact", text=" ".join(text.split())))
        else:
            if route < amm - ROUTE_BETTER_PTS:
                verdict = "does better, at"
            elif route > amm + ROUTE_WORSE_PTS:
                verdict = "does worse, at"
            else:
                verdict = "comes out about the same, at"
            text = f"Jupiter's route {via} {verdict} {_pct(route)}."
            out.append(Statement(kind="analysis", text=" ".join(text.split())))
    return out
