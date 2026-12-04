"""Wallet profile sentences, from the wallet's own trades and its behaviour tags. Pure: no I/O.

Tags are described as behaviour seen in the window, never as who the wallet is. CoinGecko's PnL
is not read here, because it can be wrong for individual wallets.
"""

from app.domain.schemas import Statement, WalletActivity, WalletTag
from app.insights import rules as r
from app.reports.narrative import fmt_usd

TAGS_NAMED = 3  # at most this many tag sentences

_BEHAVIOUR = {
    "accumulator": "it bought more {of} than it sold",
    "distributor": "it sold more {of} than it bought",
    "frequent_trader": "it made trades at a high rate",
    "large_trader": "its typical trade was large",
    "early_entrant": "its first buy {of} came soon after the top pool was created",
}


def _of(tag: WalletTag) -> str:
    return f"of {tag.subject_symbol or 'one token'}" if tag.subject_mint else ""


def _behaviour(tag: WalletTag) -> str:
    return " ".join(_BEHAVIOUR[tag.tag].format(of=_of(tag)).split())


def _tag_sentence(tag: WalletTag) -> Statement:
    n = tag.evidence_count
    return Statement(
        kind="analysis",
        text=(
            f"In this window {_behaviour(tag)} ({n} {r.plural(n, 'trade', 'trades')} support this)."
        ),
    )


def profile_read(
    activity: WalletActivity, tags: list[WalletTag], *, truncated: bool = False
) -> list[Statement]:
    if activity.trades_7d == 0:
        return [
            Statement(
                kind="fact",
                text="CoinGecko returned no trades by this wallet for the last 7 days.",
            )
        ]
    n, t = activity.trades_7d, activity.tokens_7d
    scope = "In the latest 100 trades" if truncated else "In the last 7 days"
    out = [
        Statement(
            kind="fact",
            text=(
                f"{scope} this wallet made {n:,} {r.plural(n, 'trade', 'trades')} across {t:,} "
                f"{r.plural(t, 'token', 'tokens')}: {fmt_usd(activity.buy_usd_7d)} bought and "
                f"{fmt_usd(activity.sell_usd_7d)} sold."
            ),
        )
    ]
    out.extend(_tag_sentence(tag) for tag in tags[:TAGS_NAMED])
    return out
