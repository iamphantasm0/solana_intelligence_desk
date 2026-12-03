"""Stablecoin category flags: paging, completeness and the scheduled budget."""

from typing import Any

import respx
from httpx import Response

from app.coingecko.client import CATEGORY_PAGE_SIZE
from app.services.stablecoins import (
    CATEGORY_MAX_PAGES,
    STABLE_VALUE_CATEGORIES,
    STABLECOIN_CATEGORY,
    YIELD_STABLE_CATEGORY,
    CategoryMembers,
    fetch_members,
    flag_for,
    member_ids,
    merge_members,
)
from tests.conftest import load_fixture
from tests.support import BASE, make_client


def rows(prefix: str, n: int) -> list[dict[str, Any]]:
    return [{"id": f"{prefix}{i}"} for i in range(n)]


def test_category_ids_are_the_confirmed_ones() -> None:
    assert STABLECOIN_CATEGORY == "stablecoins"
    assert YIELD_STABLE_CATEGORY == "yield-bearing-stablecoins"
    assert STABLE_VALUE_CATEGORIES == (
        "tokenized-treasuries",
        "tokenized-t-bills",
        "tokenized-money-market-fund-mmfs",
        "tokenized-credit",
        "tokenized-private-credit",
    )


def test_merge_members_is_complete_only_when_every_category_is() -> None:
    a = CategoryMembers(frozenset({"usyc"}), True)
    b = CategoryMembers(frozenset({"ousg"}), True)
    c = CategoryMembers(frozenset({"jaaa"}), False)
    assert merge_members([a, b]) == CategoryMembers(frozenset({"usyc", "ousg"}), True)
    merged = merge_members([a, c])
    assert not merged.complete and merged.ids == frozenset({"usyc", "jaaa"})
    assert flag_for("other", merged) is None and flag_for("jaaa", merged) is True


def test_member_ids_from_fixture_is_complete() -> None:
    members = member_ids([load_fixture("coins_markets_category_stablecoins")])
    assert members == CategoryMembers(frozenset({"tether", "usd-coin", "usds"}), True)


def test_member_ids_full_pages_are_incomplete() -> None:
    full = rows("a", 3)
    assert not member_ids([full, full], page_size=3).complete
    done = member_ids([rows("a", 3), rows("b", 2)], page_size=3)
    assert done.complete and len(done.ids) == 5
    assert member_ids([[]]).complete
    assert member_ids([{"error": "x"}]).complete  # not a list: treated as an empty page
    assert member_ids([[{"id": None}, "junk", {"id": "ok"}]]).ids == frozenset({"ok"})


def test_flag_for() -> None:
    complete = CategoryMembers(frozenset({"tether"}), True)
    partial = CategoryMembers(frozenset({"tether"}), False)
    assert flag_for("tether", complete) is True and flag_for("tether", partial) is True
    assert flag_for("jupiter", complete) is False
    assert flag_for("jupiter", partial) is None  # absence proves nothing
    assert flag_for(None, complete) is None and flag_for("", complete) is None


async def test_fetch_members_pages_until_short_page_at_scheduled_priority() -> None:
    client, redis, _settings, _http = make_client()
    pages = [rows("s", CATEGORY_PAGE_SIZE), load_fixture("coins_markets_category_stablecoins")]
    with respx.mock(assert_all_called=False) as router:
        route = router.get(f"{BASE}/coins/markets").mock(
            side_effect=[Response(200, json=p) for p in pages]
        )
        members = await fetch_members(client, STABLECOIN_CATEGORY)
    assert route.call_count == 2
    params = [dict(c.request.url.params) for c in route.calls]
    assert [p["page"] for p in params] == ["1", "2"]
    assert all(p["category"] == "stablecoins" and p["per_page"] == "250" for p in params)
    assert members.complete and {"tether", "s0", "s249"} <= members.ids
    # scheduled calls are counted against the scheduled budget, not the interactive one
    keys = {k.decode() async for k in redis.scan_iter("cg:budget:*")}
    assert any(k.startswith("cg:budget:scheduled:") for k in keys)
    assert not any(k.startswith("cg:budget:interactive:") for k in keys)


async def test_fetch_members_stops_at_page_cap() -> None:
    client, _redis, _settings, _http = make_client()
    with respx.mock(assert_all_called=False) as router:
        route = router.get(f"{BASE}/coins/markets").mock(
            return_value=Response(200, json=rows("s", CATEGORY_PAGE_SIZE))
        )
        members = await fetch_members(client, YIELD_STABLE_CATEGORY)
    assert route.call_count == CATEGORY_MAX_PAGES
    assert not members.complete
