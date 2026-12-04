"""Market-depth sentences: how far a sale of a standard size would move the price. Pure.

They describe a market ("selling $10K at once would move the price about 12.6%"), never a
person's position, and offer no view on whether to trade. Both costs are all-in (fees
included) on their own basis; the sentences state them and draw no verdict between them.
"""

from app.domain.schemas import DepthPool, DepthRow, Statement
from app.insights import rules as r
from app.reports.narrative import fmt_pct

HEADLINE_USD = 10_000.0  # the size the sentences talk about unless the reader picked another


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
    """Up to two sentences about the headline size: each method's all-in cost. Empty when
    neither has a number."""
    return [s for _, s in depth_parts(rows, pool, headline_usd)]


def depth_parts(
    rows: list[DepthRow], pool: DepthPool | None, headline_usd: float = HEADLINE_USD
) -> list[tuple[str, Statement]]:
    """The same sentences under a stable key: "amm" (the pool model) and "route" (Jupiter)."""
    row = next((x for x in rows if x.size_usd == headline_usd), None)
    if row is None:
        return []
    size = fmt_size(row.size_usd)
    amm = row.amm.cost_pct if row.amm.status == "ok" else None
    route = row.route.cost_pct if row.route.status in ("ok", "stale") else None
    out: list[tuple[str, Statement]] = []
    if amm is not None:
        dex = (r.dex_name(pool.dex) if pool else None) or "constant-product"
        fee = f", including its {pool.fee * 100:.2f}% fee" if pool and pool.fee is not None else ""
        text = f"Selling {size} at once through the {dex} pool alone would cost about "
        out.append(("amm", Statement(kind="fact", text=f"{text}{_pct(amm)}{fee}.")))
    if route is not None:
        hops = row.route.hops or 0
        via = f" across {hops} {r.plural(hops, 'pool', 'pools')}" if hops > 1 else ""
        if amm is not None:
            text = (
                "Jupiter's quote, which can route across venues, implies a cost of about "
                f"{_pct(route)}."
            )
        else:
            text = f"Jupiter's quote for selling {size} implies a cost of about {_pct(route)}{via}."
        kind = "analysis" if amm is not None else "fact"
        out.append(("route", Statement(kind=kind, text=text)))
    return out
