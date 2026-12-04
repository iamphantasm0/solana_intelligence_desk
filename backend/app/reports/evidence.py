"""Evidence for a report: the trades, wallets, pools, quotes and sources its statements rest
on. Pure. Ids are deterministic (``trade:<tx>``, ``wallet:<addr>``, ``pool:<addr>``,
``quote:<size_usd>``, ``source:<key>``) so the same bundle always gives the same payload."""

from datetime import datetime
from typing import Literal

from app.domain.schemas import EvidenceItem
from app.reports import narrative as n

Kind = Literal["trade", "wallet", "pool", "quote", "source"]
KIND_ORDER = ("trade", "wallet", "pool", "quote", "source")
SOURCE_URLS = {
    "coingecko": ("CoinGecko", "https://www.coingecko.com"),
    "geckoterminal": ("GeckoTerminal (CoinGecko API)", "https://www.geckoterminal.com"),
    "jupiter": ("Jupiter quote API", "https://jup.ag"),
}
SRC_TRADES = "GeckoTerminal trades (CoinGecko API)"
SRC_HOLDERS = "GeckoTerminal top holders (CoinGecko API)"
SRC_TRADERS = "GeckoTerminal top traders (CoinGecko API)"
SRC_POOL = "GeckoTerminal pools (CoinGecko API)"
SRC_QUOTE = "Jupiter quote (an estimate, not a guaranteed fill)"


def short(address: str) -> str:
    return address if len(address) <= 12 else f"{address[:4]}…{address[-4:]}"


def size_key(size_usd: float) -> str:
    return f"{size_usd:g}"


class EvidenceBook:
    def __init__(self) -> None:
        self._items: dict[str, EvidenceItem] = {}

    def _add(
        self, kind: Kind, key: str, label: str, ref: str, at: datetime | None, source: str
    ) -> str:
        item_id = f"{kind}:{key}"
        self._items.setdefault(
            item_id,
            EvidenceItem(
                id=item_id,
                kind=kind,
                label=label,
                ref=ref,
                observed_at=at,
                source=source,
            ),
        )
        return item_id

    def trade(self, tx: str, kind: str, usd: float, wallet: str, at: datetime, src: str) -> str:
        label = (
            f"Sample: one of the largest trades in the window, {kind} of {n.fmt_usd(usd)} "
            f"by {short(wallet)}"
        )
        return self._add("trade", tx, label, tx, at, src)

    def wallet(
        self, address: str, label: str, at: datetime | None, src: str, role: str = ""
    ) -> str:
        """One item per (address, role). With a role the id is ``wallet:<addr>:<role>`` (callers
        pass ``holder`` or ``trader``), so each label matches the statement that cites it, never
        another role's label. With no role the id is the plain ``wallet:<addr>`` (older reports)."""
        key = f"{address}:{role}" if role else address
        return self._add("wallet", key, label, address, at, src)

    def pool(self, address: str, label: str, at: datetime | None, src: str = SRC_POOL) -> str:
        return self._add("pool", address, label, address, at, src)

    def quote(self, size_usd: float, label: str, mint: str, at: datetime | None) -> str:
        return self._add("quote", size_key(size_usd), label, mint, at, SRC_QUOTE)

    def source(self, key: str) -> str:
        name, url = SOURCE_URLS[key]
        return self._add("source", key, name, url, None, name)

    def items(self) -> list[EvidenceItem]:
        order = {k: i for i, k in enumerate(KIND_ORDER)}
        return sorted(self._items.values(), key=lambda e: order[e.kind])  # stable
