"""Token registry (CoinGecko id <-> Solana mint), tracked-set membership and on-demand mints."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import structlog
from sqlalchemy import bindparam, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.coingecko import CoinGeckoClient, UpstreamBadRequest
from app.config import Settings
from app.domain.schemas import is_solana_address
from app.models import Token, TokenTracking

log = structlog.get_logger(__name__)

WSOL_MINT = "So11111111111111111111111111111111111111112"
SOL_ID = "solana"
WRAPPED_SOL_ID = "wrapped-solana"
UPSERT_CHUNK = 1000


@dataclass(frozen=True)
class RegistryEntry:
    coingecko_id: str
    mint: str
    symbol: str
    name: str


def build_registry_entries(coins: Sequence[Mapping[str, Any]]) -> list[RegistryEntry]:
    """Map ``/coins/list?include_platform=true`` rows to (id, mint) entries.

    Native ``solana`` has no platform, so it maps to the wSOL mint; ``wrapped-solana`` (same
    mint) is skipped. A mint claimed by several ids keeps the first; ids are unique.
    """
    entries: list[RegistryEntry] = []
    seen_mints: dict[str, str] = {}
    seen_ids: set[str] = set()
    for coin in coins:
        cid = coin.get("id")
        if not isinstance(cid, str) or not cid or cid == WRAPPED_SOL_ID or cid in seen_ids:
            continue
        if cid == SOL_ID:
            mint: Any = WSOL_MINT
        else:
            mint = (coin.get("platforms") or {}).get("solana")
        if not isinstance(mint, str) or not is_solana_address(mint):
            continue
        if mint in seen_mints:
            log.info("registry_duplicate_mint", mint=mint, kept=seen_mints[mint], skipped=cid)
            continue
        seen_mints[mint] = cid
        seen_ids.add(cid)
        symbol = str(coin.get("symbol") or cid).upper()
        entries.append(RegistryEntry(cid, mint, symbol, str(coin.get("name") or cid)))
    return entries


def select_core(
    market_rows: Sequence[Mapping[str, Any]], id_to_mint: Mapping[str, str], size: int
) -> list[tuple[str, Mapping[str, Any] | None]]:
    """Pick the core set: market rows (already in market-cap order) that resolve to a mint,
    capped at ``size``, with SOL forced in (it replaces the last entry when absent and full).
    Never pages further to fill up."""
    core: list[tuple[str, Mapping[str, Any] | None]] = []
    seen: set[str] = set()
    for row in market_rows:
        mint = id_to_mint.get(str(row.get("id")))
        if mint is None or mint in seen:
            continue
        seen.add(mint)
        core.append((mint, row))
        if len(core) >= size:
            break
    if WSOL_MINT not in seen:
        if len(core) >= size and core:
            core[-1] = (WSOL_MINT, None)
        else:
            core.append((WSOL_MINT, None))
    return core


async def _upsert_entries(session: AsyncSession, entries: Sequence[RegistryEntry]) -> None:
    # coingecko_id is UNIQUE: if an id moved to a different mint, free it on the old row first.
    existing = {
        cid: mint
        for cid, mint in (
            await session.execute(
                select(Token.coingecko_id, Token.mint).where(Token.coingecko_id.is_not(None))
            )
        ).all()
    }
    moved = [e.coingecko_id for e in entries if existing.get(e.coingecko_id, e.mint) != e.mint]
    if moved:
        log.info("registry_id_moved", count=len(moved))
        await session.execute(
            update(Token).where(Token.coingecko_id.in_(moved)).values(coingecko_id=None)
        )
    for i in range(0, len(entries), UPSERT_CHUNK):
        chunk = entries[i : i + UPSERT_CHUNK]
        stmt = pg_insert(Token).values(
            [
                {"mint": e.mint, "coingecko_id": e.coingecko_id, "symbol": e.symbol, "name": e.name}
                for e in chunk
            ]
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=[Token.mint],
            set_={
                "coingecko_id": stmt.excluded.coingecko_id,
                "symbol": stmt.excluded.symbol,
                "name": stmt.excluded.name,
                "updated_at": func.now(),
            },
        )
        await session.execute(stmt)


async def refresh_token_registry(
    session: AsyncSession, client: CoinGeckoClient, settings: Settings
) -> list[str]:
    """Rebuild the id<->mint registry and the core set. Returns the core mints in rank order."""
    coins = await client.coins_list(priority="scheduled", force=True)
    entries = build_registry_entries(coins.data)
    await _upsert_entries(session, entries)
    id_to_mint = {e.coingecko_id: e.mint for e in entries}

    markets = await client.coins_markets_category(
        per_page=settings.CORE_SET_SIZE, priority="scheduled", force=True
    )
    core = select_core(markets.data, id_to_mint, settings.CORE_SET_SIZE)

    params: list[dict[str, Any]] = []
    for mint, row in core:
        p: dict[str, Any] = {"b_mint": mint}
        if row is not None:
            p["b_rank"] = row.get("market_cap_rank")
            p["b_image"] = row.get("image") or None
            p["b_symbol"] = str(row.get("symbol") or "").upper() or None
            p["b_name"] = row.get("name") or None
        params.append(p)
    # Rows without a market row (forced SOL) keep their stored metadata via COALESCE.
    for p in params:
        p.setdefault("b_rank", None)
        p.setdefault("b_image", None)
        p.setdefault("b_symbol", None)
        p.setdefault("b_name", None)
    stmt = (
        update(Token)
        .where(Token.mint == bindparam("b_mint"))
        .values(
            tracking=TokenTracking.core,
            market_cap_rank=func.coalesce(bindparam("b_rank"), Token.market_cap_rank),
            image_url=func.coalesce(bindparam("b_image"), Token.image_url),
            symbol=func.coalesce(bindparam("b_symbol"), Token.symbol),
            name=func.coalesce(bindparam("b_name"), Token.name),
        )
    )
    if params:
        await (await session.connection()).execute(stmt, params)

    core_mints = [m for m, _ in core]
    await session.execute(
        update(Token)
        .where(Token.tracking == TokenTracking.core, Token.mint.not_in(core_mints))
        .values(tracking=TokenTracking.none, market_cap_rank=None)
    )
    await session.commit()
    log.info("registry_refreshed", registry=len(entries), core=len(core_mints))
    return core_mints


async def refresh_watch_set(
    session: AsyncSession,
    watchlisted: Sequence[tuple[str, int, datetime]],
    cap: int,
) -> list[str]:
    """Pick up to ``cap`` non-core watchlisted mints: most watchers first, then most recently
    added. Everything else that was ``watch`` goes back to ``none``."""
    core = set(
        (await session.execute(select(Token.mint).where(Token.tracking == TokenTracking.core)))
        .scalars()
        .all()
    )
    known = (
        set(
            (
                await session.execute(
                    select(Token.mint).where(Token.mint.in_([w[0] for w in watchlisted]))
                )
            )
            .scalars()
            .all()
        )
        if watchlisted
        else set()
    )
    ordered = sorted(watchlisted, key=lambda w: (-w[1], -w[2].timestamp()))
    chosen: list[str] = []
    for mint, _count, _added in ordered:
        if mint in core or mint not in known or mint in chosen:
            continue
        chosen.append(mint)
        if len(chosen) >= cap:
            break
    await session.execute(
        update(Token)
        .where(Token.tracking == TokenTracking.watch, Token.mint.not_in(chosen))
        .values(tracking=TokenTracking.none)
    )
    if chosen:
        await session.execute(
            update(Token).where(Token.mint.in_(chosen)).values(tracking=TokenTracking.watch)
        )
    await session.commit()
    log.info("watch_set_refreshed", watch=len(chosen), requested=len(watchlisted))
    return chosen


async def resolve_mint(session: AsyncSession, client: CoinGeckoClient, mint: str) -> Token | None:
    """Return the token for ``mint``; create an untracked row from on-chain data if unknown.

    Raises ``ValueError`` for an invalid address before any upstream call. Returns ``None``
    when the upstream says the token does not exist (404).
    """
    if not is_solana_address(mint):
        raise ValueError("invalid solana address")
    token = await session.get(Token, mint)
    if token is not None:
        return token
    try:
        cached = await client.onchain_token(mint)
    except UpstreamBadRequest as exc:
        if exc.status == 404:
            return None
        raise
    attrs = ((cached.data or {}).get("data") or {}).get("attributes") or {}
    if not attrs:
        return None
    symbol = str(attrs.get("symbol") or "?")
    stmt = (
        pg_insert(Token)
        .values(
            mint=mint,
            symbol=symbol,
            name=str(attrs.get("name") or symbol),
            image_url=attrs.get("image_url") or None,
            tracking=TokenTracking.none,
        )
        .on_conflict_do_nothing(index_elements=[Token.mint])
    )
    await session.execute(stmt)
    await session.commit()
    return await session.get(Token, mint, populate_existing=True)
