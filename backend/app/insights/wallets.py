"""Token wallet sentences: who bought, and how concentrated the holders are. Pure: no I/O.

Only trade flow and holder percentages feed these sentences. CoinGecko's PnL figures can be
wrong for single wallets, so nothing here reads them, and wallets are never given a character
(no "whale", "insider" or "bot").
"""

from datetime import datetime

from app.domain.schemas import HolderSummary, Statement, TraderSummary
from app.insights import rules as r
from app.reports.narrative import fmt_pct


def _span(start: datetime | None, end: datetime | None) -> str | None:
    if start is None or end is None:
        return None
    minutes = round((end - start).total_seconds() / 60)
    if minutes < 1:
        return "under a minute"
    if minutes < 90:
        return f"about {minutes} {r.plural(minutes, 'minute', 'minutes')}"
    hours = round(minutes / 60)
    if hours < 48:
        return f"about {hours} hours"
    return f"about {round(hours / 24)} days"


def _sample(summary: TraderSummary) -> str:
    span = _span(summary.window_start, summary.window_end)
    trades = f"the latest {summary.trade_count:,} trades"
    return f"{trades} ({span})" if span else trades


def _buying(summary: TraderSummary) -> Statement | None:
    if summary.trade_count < r.MIN_WALLET_TRADES or summary.top5_buy_share is None:
        return None
    sample = _sample(summary)
    if summary.buyer_wallets <= r.TOP_BUYERS_NAMED:
        n = summary.buyer_wallets
        who = f"{r.cap_word(n)} {r.plural(n, 'wallet', 'wallets')}"
        return Statement(kind="fact", text=f"{who} made all of the buying in {sample}.")
    return Statement(
        kind="analysis",
        text=(
            f"{r.cap_word(r.TOP_BUYERS_NAMED)} wallets made {r.pct0(summary.top5_buy_share)} "
            f"of the buying in {sample}."
        ),
    )


def _net(summary: TraderSummary) -> Statement | None:
    if summary.trade_count < r.MIN_WALLET_TRADES or summary.distinct_wallets == 0:
        return None
    n = summary.distinct_wallets
    return Statement(
        kind="fact",
        text=(
            f"Of {n:,} {r.plural(n, 'wallet', 'wallets')} trading, {summary.net_buyer_wallets:,} "
            f"bought more than they sold and {summary.net_seller_wallets:,} sold more than "
            "they bought."
        ),
    )


def _holders(holders: HolderSummary | None) -> Statement | None:
    if holders is None or holders.top10_pct is None:
        return None
    n = len(holders.holders)
    if n >= 10:
        who = "The ten largest holders"
    else:
        who = f"The {r.word(n)} listed holders" if n > 1 else "The only listed holder"
    verb = "own" if n != 1 else "owns"
    return Statement(kind="fact", text=f"{who} {verb} {fmt_pct(holders.top10_pct)} of supply.")


def wallet_parts(
    summary: TraderSummary | None, holders: HolderSummary | None
) -> list[tuple[str, Statement]]:
    """The sentences, each under a stable key ("buying", "net", "holders"), so a caller can attach
    what a sentence rests on without reading its wording."""
    named = [
        ("buying", _buying(summary) if summary else None),
        ("net", _net(summary) if summary else None),
        ("holders", _holders(holders)),
    ]
    return [(key, s) for key, s in named if s is not None]


def wallet_read(summary: TraderSummary | None, holders: HolderSummary | None) -> list[Statement]:
    """One to three sentences; fewer when the inputs are missing or too thin."""
    return [s for _, s in wallet_parts(summary, holders)]
