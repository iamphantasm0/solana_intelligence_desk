"""Co-trading rows for the wallet profile: the SQL signal plus token symbols and links."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.schemas import CoTraderEvidence, CoTraderRow, CoTraderToken
from app.intelligence.relationships import co_trading_pairs
from app.models.token import Token

SOLSCAN = "https://solscan.io"


async def co_trader_rows(session: AsyncSession, wallet: str) -> list[CoTraderRow]:
    found = await co_trading_pairs(session, wallet)
    if not found:
        return []
    mints = {m for c in found for m in c.tokens}
    rows = await session.execute(select(Token.mint, Token.symbol).where(Token.mint.in_(mints)))
    symbols = {mint: symbol for mint, symbol in rows.all()}
    return [
        CoTraderRow(
            address=c.wallet,
            explorer_url=f"{SOLSCAN}/account/{c.wallet}",
            tokens=[CoTraderToken(mint=m, symbol=symbols.get(m)) for m in c.tokens],
            token_count=len(c.tokens),
            paired_trades=c.paired_trades,
            evidence=[
                CoTraderEvidence(tx_hash=h, explorer_url=f"{SOLSCAN}/tx/{h}") for h in c.evidence
            ],
        )
        for c in found
    ]
