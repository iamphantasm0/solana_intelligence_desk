"""Stablecoin and stable-value flags from CoinGecko categories, set once a day for the tracked
tokens.

Category ids (confirmed against ``/coins/categories/list``):

- ``stablecoins`` -> ``is_stablecoin``
- ``yield-bearing-stablecoins`` -> ``is_yield_stable``
- ``tokenized-treasuries``, ``tokenized-t-bills``, ``tokenized-money-market-fund-mmfs``,
  ``tokenized-credit``, ``tokenized-private-credit`` -> ``is_stable_value`` (a token in any one)

Each category is read page by page from ``/coins/markets`` (250 coins a page, market-cap order)
at scheduled priority, so the budget guard applies; at most ``CATEGORY_MAX_PAGES`` pages per
category. The stable-value categories are small, so a normal day costs about 7 calls.

A tracked token found in a category gets ``True``. A token not found gets ``False`` only when
the category (every category, for the stable-value flag) was read to its last page; otherwise
its flag is ``None`` (not known), and the insights fall back to the behaviour rules for it.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import structlog
from sqlalchemy import bindparam, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.coingecko import CoinGeckoClient
from app.coingecko.client import CATEGORY_PAGE_SIZE
from app.models import Token, TokenTracking

log = structlog.get_logger(__name__)

STABLECOIN_CATEGORY = "stablecoins"
YIELD_STABLE_CATEGORY = "yield-bearing-stablecoins"
STABLE_VALUE_CATEGORIES = (
    "tokenized-treasuries",
    "tokenized-t-bills",
    "tokenized-money-market-fund-mmfs",
    "tokenized-credit",
    "tokenized-private-credit",
)
CATEGORY_MAX_PAGES = 2


@dataclass(frozen=True)
class CategoryMembers:
    ids: frozenset[str]
    complete: bool  # the last page was reached, so absence means "not a member"


def member_ids(pages: Sequence[Any], page_size: int = CATEGORY_PAGE_SIZE) -> CategoryMembers:
    """Coin ids from ``/coins/markets`` pages. Complete when a page came back short."""
    ids: set[str] = set()
    complete = False
    for page in pages:
        rows = page if isinstance(page, list) else []
        ids.update(str(r["id"]) for r in rows if isinstance(r, Mapping) and r.get("id"))
        if len(rows) < page_size:
            complete = True
            break
    return CategoryMembers(frozenset(ids), complete)


def merge_members(members: Sequence[CategoryMembers]) -> CategoryMembers:
    """Membership of any of several categories: complete only when every one is."""
    ids: set[str] = set()
    for m in members:
        ids |= m.ids
    return CategoryMembers(frozenset(ids), all(m.complete for m in members))


def flag_for(coingecko_id: str | None, members: CategoryMembers) -> bool | None:
    if not coingecko_id:
        return None
    if coingecko_id in members.ids:
        return True
    return False if members.complete else None


async def fetch_members(client: CoinGeckoClient, category: str) -> CategoryMembers:
    pages: list[Any] = []
    for page in range(1, CATEGORY_MAX_PAGES + 1):
        res = await client.coins_markets_category_members(
            category, page, priority="scheduled", force=True
        )
        pages.append(res.data)
        rows = res.data if isinstance(res.data, list) else []
        if len(rows) < CATEGORY_PAGE_SIZE:
            break
    members = member_ids(pages)
    if not members.complete:
        log.warning("stablecoin_category_incomplete", category=category, pages=len(pages))
    return members


async def refresh_stablecoin_flags(session: AsyncSession, client: CoinGeckoClient) -> int:
    """Set ``is_stablecoin``, ``is_yield_stable`` and ``is_stable_value`` on core and watch
    tokens. Returns the number of tokens flagged as any kind."""
    stable = await fetch_members(client, STABLECOIN_CATEGORY)
    yielding = await fetch_members(client, YIELD_STABLE_CATEGORY)
    value = merge_members([await fetch_members(client, c) for c in STABLE_VALUE_CATEGORIES])
    tokens = (
        await session.execute(
            select(Token.mint, Token.coingecko_id).where(
                Token.tracking.in_([TokenTracking.core, TokenTracking.watch])
            )
        )
    ).all()
    params = [
        {
            "b_mint": mint,
            "b_stable": flag_for(cid, stable),
            "b_yield": flag_for(cid, yielding),
            "b_value": flag_for(cid, value),
        }
        for mint, cid in tokens
    ]
    if params:
        stmt = (
            update(Token)
            .where(Token.mint == bindparam("b_mint"))
            .values(
                is_stablecoin=bindparam("b_stable"),
                is_yield_stable=bindparam("b_yield"),
                is_stable_value=bindparam("b_value"),
            )
        )
        await (await session.connection()).execute(stmt, params)
    await session.commit()
    flagged = sum(1 for p in params if p["b_stable"] or p["b_yield"] or p["b_value"])
    log.info("stablecoin_flags_refreshed", tokens=len(params), flagged=flagged)
    return flagged
