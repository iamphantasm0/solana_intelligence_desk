"""Deterministic report sentences (templates only, no LLM). Facts state numbers; analysis
statements interpret them neutrally and only through values that a fact also states. Every
formatter accepts None and never prints NaN, None or Infinity."""

import math
import re
from collections.abc import Iterable, Mapping

from app.domain.schemas import Statement
from app.insights.rules import dex_name, times, vol_band

Values = Mapping[str, float | str | None]

# Words that would turn a description into advice. "Buys"/"sells" as trade counts, "buy/sell
# ratio" and "buy transactions" are descriptive and allowed; "buy"/"sell" as a call to act is not.
ADVICE_RE = re.compile(
    r"\b(sell signal|buy signal|should|recommend\w*|safe|safer|safest|safely|unsafe|risky"
    r"|scam|rug|guarantee\w*|invest\w*|opportunit\w*)\b"
    r"|\b(?:to|you|we|now|must|could)\s+(?:buy|sell)\b"
    r"|\b(?:buy|sell)(?:ing)?\s+(?:now|it|this|these|them|the dip)\b",
    re.IGNORECASE,
)


def advice_words(texts: Iterable[str]) -> list[str]:
    """Every advice-like phrase found in ``texts`` (empty when the wording is neutral)."""
    return [m.group(0) for t in texts for m in ADVICE_RE.finditer(t)]


NO_VALUE = "not available"
NOT_ADVICE = "This report is analysis of public market data. It is not financial advice."
NO_MARKET_NOTE = "Market-cap data not available from CoinGecko."
MARKET_FAILED_NOTE = "CoinGecko market data was unavailable when this report was generated."

SOURCE_LABELS = {
    "coingecko_aggregate": "CoinGecko aggregate volume, all markets",
    "onchain_top_pool": "On-chain volume, top DEX pool",
}
ONCHAIN_ALL_POOLS = "On-chain, all pools"
ONCHAIN_TOP_POOLS = "On-chain, top pools"

REASON_TEXT = {
    "data_unavailable": "the data was temporarily unavailable",
    "insufficient_history": "there is not enough volume history yet (3 or more days are needed)",
    "zero_baseline": "the typical daily volume is zero, so there is nothing to compare with",
    "baseline_too_low": (
        "the typical daily volume is below $10,000, so a comparison would be misleading"
    ),
    "baseline_stale": "the volume history is out of date",
    "top_pool_changed": "the top pool changed, so the comparison history restarted",
    "no_liquidity": "no liquidity was reported",
    "no_pools": "no pools were found",
    "no_sells": "there were no sells in the last 24 hours",
    "not_supported_for_token": "CoinGecko does not provide it for this token",
    "not_meaningful_for_base_asset": "it is not meaningful for SOL, the base asset of most pools",
}
INDICATOR_NAMES = {
    "volume_vs_median": "Volume versus 7-day median",
    "dex_volume_to_liquidity": "DEX volume to liquidity",
    "top_pool_share": "Top pool share",
    "buy_sell_ratio": "Buy/sell ratio",
}
COMPONENT_NAMES = {
    "token_detail": "Market and on-chain data",
    "price_chart_30d": "The 30-day price history",
    "pools": "The pool list",
    "wallets": "Wallet activity",
    "wallets_activity": "Recent wallet activity",
    "wallets_top_traders": "The top traders list",
    "wallets_holders": "The holder list",
    "depth": "Market depth",
}


def reason_text(reason: str | None) -> str:
    if not reason:
        return "the value could not be computed"
    return REASON_TEXT.get(reason, reason.replace("_", " "))


# -- formatters ------------------------------------------------------------------------------


def num(v: object) -> float | None:
    """A finite number or None (bools, strings, NaN and infinities are None)."""
    if isinstance(v, bool) or not isinstance(v, int | float):
        return None
    f = float(v)
    return f if math.isfinite(f) else None


MINUS = "−"


def minus(text: str) -> str:
    """A leading hyphen-minus becomes the true minus sign, "−"."""
    return MINUS + text[1:] if text.startswith("-") else text


def fmt_usd(v: object) -> str:
    f = num(v)
    if f is None:
        return NO_VALUE
    sign = MINUS if f < 0 else ""
    a = abs(f)
    for limit, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if a >= limit:
            return f"{sign}${a / limit:,.1f}{suffix}"
    return f"{sign}${a:,.2f}"


def fmt_price(v: object) -> str:
    f = num(v)
    if f is None:
        return NO_VALUE
    a = abs(f)
    if a >= 1000:
        return f"${f:,.0f}"
    if a >= 1:
        return f"${f:,.2f}"
    if a >= 0.01:
        return f"${f:.4f}"
    if a == 0:
        return "$0"
    return f"${f:.4g}" if a >= 1e-4 else f"${f:.2e}"


def fmt_pct(v: object, *, signed: bool = False) -> str:
    """``v`` is already in percent points (1.5 -> 1.5%)."""
    f = num(v)
    if f is None:
        return NO_VALUE
    digits = 1 if abs(f) < 100 else 0
    return minus(f"{f:+,.{digits}f}%" if signed else f"{f:,.{digits}f}%")


def fmt_fraction_pct(v: object, *, signed: bool = False) -> str:
    """``v`` is a fraction (0.443 -> 44%)."""
    f = num(v)
    if f is None:
        return NO_VALUE
    p = f * 100.0
    digits = 0 if abs(p) >= 10 else 1
    return minus(f"{p:+,.{digits}f}%" if signed else f"{p:,.{digits}f}%")


def fmt_ratio(v: object) -> str:
    f = num(v)
    return NO_VALUE if f is None else f"{f:,.2f}"


def fmt_int(v: object) -> str:
    f = num(v)
    return NO_VALUE if f is None else f"{f:,.0f}"


def has(values: Values, *keys: str) -> bool:
    return all(num(values.get(k)) is not None for k in keys)


def _n(values: Values, key: str) -> float:
    return num(values.get(key)) or 0.0


def fact(text: str, *refs: str) -> Statement:
    return Statement(kind="fact", text=text, refs=list(refs))


def analysis(text: str, *refs: str) -> Statement:
    return Statement(kind="analysis", text=text, refs=list(refs))


# -- sections --------------------------------------------------------------------------------


def market_statements(values: Values, *, listed: bool, market_missing: bool) -> list[Statement]:
    out: list[Statement] = []
    if market_missing:
        out.append(fact(MARKET_FAILED_NOTE if listed else NO_MARKET_NOTE))
    if has(values, "price_usd"):
        out.append(fact(f"Price is {fmt_price(values['price_usd'])}.", "price_usd"))
    elif has(values, "onchain_price_usd"):
        out.append(
            fact(
                f"On-chain price is {fmt_price(values['onchain_price_usd'])} (GeckoTerminal).",
                "onchain_price_usd",
            )
        )
    if has(values, "market_cap_usd"):
        refs = ["market_cap_usd"]
        rank = ""
        if has(values, "market_cap_rank"):
            rank = f" (rank #{fmt_int(values['market_cap_rank'])})"
            refs.append("market_cap_rank")
        cap = fmt_usd(values["market_cap_usd"])
        out.append(fact(f"Market capitalisation is {cap}{rank}.", *refs))
    if has(values, "volume_24h_usd"):
        out.append(
            fact(
                f"24h trading volume across all markets was {fmt_usd(values['volume_24h_usd'])}.",
                "volume_24h_usd",
            )
        )
    if has(values, "onchain_volume_24h_usd"):
        out.append(
            fact(
                "24h on-chain DEX volume across all pools was "
                f"{fmt_usd(values['onchain_volume_24h_usd'])} (GeckoTerminal).",
                "onchain_volume_24h_usd",
            )
        )
    return out


def _direction(v: float) -> str:
    return "higher" if v > 0 else "lower" if v < 0 else "unchanged"


def performance_statements(values: Values) -> list[Statement]:
    out: list[Statement] = []
    for key, label in (
        ("change_24h_pct", "24 hours"),
        ("change_7d_pct", "7 days"),
        ("change_30d_pct", "30 days"),
    ):
        if has(values, key):
            text = f"Price changed {fmt_pct(values[key], signed=True)} over {label}."
            out.append(fact(text, key))
    longer = "change_30d_pct" if has(values, "change_30d_pct") else "change_7d_pct"
    window = "30-day window" if longer == "change_30d_pct" else "past 7 days"
    if has(values, longer, "change_24h_pct"):
        d_long, d_day = _n(values, longer), _n(values, "change_24h_pct")
        out.append(
            analysis(
                f"Over the {window} the price is {_direction(d_long)} "
                f"({fmt_pct(d_long, signed=True)}), while the latest 24 hours moved "
                f"{fmt_pct(d_day, signed=True)}.",
                longer,
                "change_24h_pct",
            )
        )
    return out


def liquidity_statements(values: Values) -> list[Statement]:
    out: list[Statement] = []
    if has(values, "liquidity_total_usd", "liquidity_pool_count"):
        out.append(
            fact(
                "Reserves across the token's top "
                f"{fmt_int(values['liquidity_pool_count'])} pools total "
                f"{fmt_usd(values['liquidity_total_usd'])}.",
                "liquidity_total_usd",
                "liquidity_pool_count",
            )
        )
    if has(values, "top_pool_reserve_usd"):
        name = values.get("top_pool_name")
        dex = dex_name(str(values["top_pool_dex"])) if values.get("top_pool_dex") else None
        where = f"{name} on {dex}" if name and dex else str(name or "the top pool")
        out.append(
            fact(
                f"The largest pool is {where}, with {fmt_usd(values['top_pool_reserve_usd'])} "
                "in reserves.",
                "top_pool_reserve_usd",
            )
        )
    if has(values, "top_pool_share", "top_pool_reserve_usd"):
        share = _n(values, "top_pool_share")
        pct = fmt_fraction_pct(share)
        text = (
            f"Liquidity is concentrated: {pct} of on-chain liquidity sits in the top pool."
            if share >= 0.5
            else f"Liquidity is spread across pools: the top pool holds {pct} of on-chain "
            "liquidity."
        )
        out.append(
            analysis(
                text,
                "top_pool_share",
                "top_pool_reserve_usd",
            )
        )
    return out


def activity_statements(values: Values, volume_source: str | None) -> list[Statement]:
    out: list[Statement] = []
    src = SOURCE_LABELS.get(volume_source or "", "volume")
    if has(values, "volume_vs_median"):
        v = _n(values, "volume_vs_median")
        out.append(
            fact(
                f"24h volume is {times(1.0 + v)} its median day of the last 7 days ({src}).",
                "volume_vs_median",
            )
        )
        out.append(analysis(f"Trading volume is {vol_band(v)}.", "volume_vs_median"))
    if has(values, "dex_volume_to_liquidity"):
        r = _n(values, "dex_volume_to_liquidity")
        out.append(
            fact(
                f"{INDICATOR_NAMES['dex_volume_to_liquidity']} is {fmt_ratio(r)} "
                f"({ONCHAIN_ALL_POOLS}).",
                "dex_volume_to_liquidity",
            )
        )
        size = f"{fmt_fraction_pct(r)} of" if r < 1.0 else f"{fmt_ratio(r)} times"
        out.append(
            analysis(
                f"Over 24 hours, DEX trading volume equalled {size} on-chain liquidity.",
                "dex_volume_to_liquidity",
            )
        )
    if has(values, "top_pool_share"):
        out.append(
            fact(
                f"{INDICATOR_NAMES['top_pool_share']} is "
                f"{fmt_fraction_pct(values['top_pool_share'])} ({ONCHAIN_TOP_POOLS}).",
                "top_pool_share",
            )
        )
    if has(values, "buy_sell_ratio"):
        r = _n(values, "buy_sell_ratio")
        out.append(
            fact(
                f"{INDICATOR_NAMES['buy_sell_ratio']} over 24 hours is {fmt_ratio(r)} "
                f"({ONCHAIN_TOP_POOLS}).",
                "buy_sell_ratio",
            )
        )
        if abs(r - 1.0) < 0.02:
            text = "Buy and sell counts were about equal over the last 24 hours."
        elif r > 1.0:
            text = "Buy transactions outnumbered sell transactions over the last 24 hours."
        else:
            text = "Sell transactions outnumbered buy transactions over the last 24 hours."
        out.append(analysis(text, "buy_sell_ratio"))
    return out


def notes_statements(
    unavailable: Mapping[str, str],
    null_indicators: Mapping[str, str | None],
    extra: list[str],
    coverage: list[str] | None = None,
) -> list[Statement]:
    out: list[Statement] = []
    for key, reason in unavailable.items():
        name = COMPONENT_NAMES.get(key, key.replace("_", " ").capitalize())
        out.append(fact(f"{name} could not be retrieved: {reason_text(reason)}."))
    for key, why in null_indicators.items():
        name = INDICATOR_NAMES.get(key, key)
        out.append(fact(f"{name} is not shown because {reason_text(why)}."))
    out.extend(fact(text) for text in extra)
    out.extend(fact(text) for text in coverage or [])
    out.append(fact(NOT_ADVICE))
    return out
