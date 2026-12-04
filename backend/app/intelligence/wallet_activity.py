"""Who is trading a token: per-wallet flows from recent trades, and holder concentration.

Pure functions: sums are exact (Decimal) and converted to float only at the schema boundary.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from app.domain.schemas import HolderRow, HolderSummary, TraderSummary, WalletFlow, to_float, to_int
from app.intelligence.trades import TradeEvent

TOP_BUYERS = 5
MAX_WALLETS = 10
SAMPLE_TXS = 3
HOLDERS_SHOWN_TOP = 10
SOLANA_EXPLORER = "https://solscan.io/account/"
# Holder percentages that sum past this are bad upstream data, not a concentration.
MAX_HOLDER_TOTAL_PCT = 100.5

_ZERO = Decimal(0)


@dataclass
class _Acc:
    buys: int = 0
    sells: int = 0
    buy_usd: Decimal = _ZERO
    sell_usd: Decimal = _ZERO
    tx_hashes: list[str] = field(default_factory=list)


def _accumulate(events: list[TradeEvent]) -> dict[str, _Acc]:
    by_wallet: dict[str, _Acc] = defaultdict(_Acc)
    for e in events:
        acc = by_wallet[e.wallet]
        if e.kind == "buy":
            acc.buys += 1
            acc.buy_usd += e.volume_usd
        else:
            acc.sells += 1
            acc.sell_usd += e.volume_usd
        if e.kind == "buy" and e.tx_hash not in acc.tx_hashes:
            acc.tx_hashes.append(e.tx_hash)
    return by_wallet


def _top_buyers(by_wallet: dict[str, _Acc]) -> list[tuple[str, _Acc]]:
    """Largest buyers by USD bought; ties by address."""
    buyers = [(w, a) for w, a in by_wallet.items() if a.buy_usd > 0]
    buyers.sort(key=lambda p: (-p[1].buy_usd, p[0]))
    return buyers[:TOP_BUYERS]


def _flow(wallet: str, a: _Acc) -> WalletFlow:
    return WalletFlow(
        address=wallet,
        buys=a.buys,
        sells=a.sells,
        buy_usd=float(a.buy_usd),
        sell_usd=float(a.sell_usd),
        net_usd=float(a.buy_usd - a.sell_usd),
    )


def summarise_traders(events: list[TradeEvent]) -> TraderSummary:
    """Totals and per-wallet flows. `wallets` holds the largest by USD traded (ties by
    address); `top5_buy_share` is the five largest buyers' share of all buy USD (None without
    buys)."""
    by_wallet = _accumulate(events)
    total_buy = sum((a.buy_usd for a in by_wallet.values()), _ZERO)
    total_sell = sum((a.sell_usd for a in by_wallet.values()), _ZERO)
    share: float | None = None
    if total_buy > 0:
        share = float(sum((a.buy_usd for _, a in _top_buyers(by_wallet)), _ZERO) / total_buy)
    ranked = sorted(by_wallet.items(), key=lambda p: (-(p[1].buy_usd + p[1].sell_usd), p[0]))
    return TraderSummary(
        trade_count=len(events),
        distinct_wallets=len(by_wallet),
        buyer_wallets=sum(1 for a in by_wallet.values() if a.buys),
        net_buyer_wallets=sum(1 for a in by_wallet.values() if a.buy_usd > a.sell_usd),
        net_seller_wallets=sum(1 for a in by_wallet.values() if a.sell_usd > a.buy_usd),
        total_buy_usd=float(total_buy),
        total_sell_usd=float(total_sell),
        top5_buy_share=share,
        window_start=min((e.block_time for e in events), default=None),
        window_end=max((e.block_time for e in events), default=None),
        wallets=[_flow(w, a) for w, a in ranked[:MAX_WALLETS]],
    )


def concentration_evidence(events: list[TradeEvent]) -> dict[str, Any]:
    """The five largest buyers with up to three of their buy transactions each."""
    by_wallet = _accumulate(events)
    return {
        "wallets": [
            {
                "address": w,
                "buy_usd": float(a.buy_usd),
                "buys": a.buys,
                "tx_hashes": a.tx_hashes[:SAMPLE_TXS],
            }
            for w, a in _top_buyers(by_wallet)
        ],
        "trade_count": len(events),
    }


def _opt_str(v: Any) -> str | None:
    return v.strip() if isinstance(v, str) and v.strip() else None


def _decimal(v: Any) -> Decimal | None:
    if v is None or isinstance(v, bool):
        return None
    try:
        d = Decimal(str(v).strip())
    except InvalidOperation:
        return None
    return d if d.is_finite() else None


def holder_concentration(raw_holders: Any) -> HolderSummary:
    """Top-10 and top-40 shares (percent points) from the top_holders response."""
    attrs = ((raw_holders or {}).get("data") or {}).get("attributes") or {}
    rows: list[HolderRow] = []
    for item in attrs.get("holders") or []:
        if not isinstance(item, dict) or not isinstance(item.get("address"), str):
            continue
        rank = to_int(item.get("rank"))
        if rank is None:
            continue
        rows.append(
            HolderRow(
                rank=rank,
                address=item["address"],
                label=_opt_str(item.get("label")),
                percentage=to_float(item.get("percentage")),
                amount=to_float(item.get("amount")),
                value_usd=to_float(item.get("value")),
                explorer_url=f"{SOLANA_EXPLORER}{item['address']}",
            )
        )
    rows.sort(key=lambda r: r.rank)
    updated = attrs.get("last_updated_at")
    last_updated: datetime | None = None
    if isinstance(updated, str):
        try:
            last_updated = datetime.fromisoformat(updated.replace("Z", "+00:00"))
        except ValueError:
            last_updated = None
    top10: float | None = None
    top40: float | None = None
    pcts = [d for r in rows if (d := _decimal(r.percentage)) is not None]
    if len(pcts) == len(rows) and rows:
        total = float(sum(pcts, _ZERO))
        if total <= MAX_HOLDER_TOTAL_PCT:
            top40 = total
            top10 = float(sum(pcts[:HOLDERS_SHOWN_TOP], _ZERO))
    return HolderSummary(
        top10_pct=top10, top40_pct=top40, holders=rows, last_updated_at=last_updated
    )
