"""Stub CoinGecko Pro server for end-to-end tests. Standard library only.

Serves the recorded fixtures under ``/api/v3`` so the e2e stack never calls the real API.

    python tests/stub_server.py [--port 9010] [--fixtures tests/fixtures/coingecko]

Known entities: SOL, JUP, BONK, the on-chain-only "Warren" token and the fixture pool.
Anything else returns 404. ``POST /__control/mode {"mode": "ok" | "fail"}`` switches every API
path to 500 (and back). The ``x-cg-pro-api-key`` header is ignored.

A Jupiter route is served too: ``GET /swap/v2/order`` (quote only; any ``taker`` is refused with
400). WARREN gets a hand-made two-hop quote (the recorded ones are single-hop RFQ answers), every
other mint a recorded quote. The ``x-api-key`` header is ignored.

Pool data for tokens without their own recording (JUP, BONK) reuses the SOL pool fixtures.
Chart data for coin ids without their own recording reuses the SOL market-chart fixtures.
"""

import argparse
import json
import sys
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

PREFIX = "/api/v3"
NET = "/onchain/networks/solana"
SOL = "So11111111111111111111111111111111111111112"
JUP = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"
BONK = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
WARREN = "F48FcVZSX7yj17mN8ig4GQKY6gM4QK3gzRgxTrTegam4"

# mint -> (onchain token fixture, pools fixture)
TOKENS = {
    SOL: ("onchain_token_sol_top_pools", "onchain_token_pools_sol"),
    JUP: ("onchain_token_jup", "onchain_token_pools_sol"),
    BONK: ("onchain_token_bonk", "onchain_token_pools_sol"),
    WARREN: ("onchain_token_onchain_only", "onchain_token_pools_onchain_only"),
}
INFO = {
    JUP: "onchain_token_info_jup",
    BONK: "onchain_token_info_bonk",
    WARREN: "onchain_token_info_onchain_only",
}
COINS = {
    "solana": "coins_id_solana",
    "jupiter-exchange-solana": "coins_id_jupiter",
    "bonk": "coins_id_bonk",
}
DAILY_CHART = {
    "solana": "market_chart_solana_8d_daily",
    "jupiter-exchange-solana": "market_chart_jupiter-exchange-solana_8d_daily",
    "bonk": "market_chart_bonk_8d_daily",
}

# Wallet-intelligence docs keyed by the last path segment (the same recording for every mint).
WALLET_TOKEN_DOCS = {
    "top_traders": "onchain_token_top_traders_longtail",
    "top_holders": "onchain_token_top_holders_longtail",
}

JUPITER_ORDER = "/swap/v2/order"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"

STATE = {"mode": "ok"}


class Fixtures:
    def __init__(self, root: Path) -> None:
        self.root = root
        self._cache: dict[str, Any] = {}

    def get(self, name: str) -> Any:
        return self._load(self.root / f"{name}.json")

    def jupiter(self, name: str) -> Any:
        return self._load(self.root.parent / "jupiter" / f"{name}.json")

    def _load(self, path: Path) -> Any:
        key = str(path)
        if key not in self._cache:
            self._cache[key] = json.loads(path.read_text(encoding="utf-8"))
        return deepcopy(self._cache[key])


class NotFound(Exception):
    pass


def wallet_trades_doc(fx: Fixtures, address: str) -> Any:
    """The recorded wallet trades, made to belong to ``address`` and to be recent (the profile
    reads a 7-day window). The first four become $600 buys of JUP, so the accumulator tag shows."""
    doc = fx.get("wallet_trades_1")
    now = datetime.now(UTC)
    for i, row in enumerate(doc["data"]):
        a = row["attributes"]
        a["tx_from_address"] = address
        a["block_timestamp"] = (now - timedelta(minutes=5 + i)).strftime("%Y-%m-%dT%H:%M:%SZ")
        if i < 4:
            a.update(
                kind="buy",
                from_token_address=SOL,
                to_token_address=JUP,
                volume_in_usd="600",
                is_anomalous=False,
            )
    return doc


def jupiter_quote(fx: Fixtures, q: dict[str, str]) -> Any:
    """A Jupiter V2 /order answer (quote only) for the requested input mint and amount."""
    if "taker" in q:
        raise NotFound("taker is not accepted by this stub")  # SID must never ask for a swap
    if q.get("outputMint") != USDC or not (q.get("amount") or "").isdigit():
        raise NotFound(JUPITER_ORDER)
    if q.get("inputMint") != WARREN:
        doc = fx.jupiter("quote_v2_order_jup")
        doc["inputMint"] = q["inputMint"]
        return doc
    # Hand-made two-hop route (a $-sized quote that scales with the amount): 0.9 of the input
    # value comes back, split across a Meteora hop and a Raydium hop.
    amount = int(q["amount"])
    in_usd = amount / 10**6 * 0.0593
    out_usd = in_usd * 0.94
    out_raw = int(out_usd * 10**6)
    doc = fx.jupiter("quote_v2_order_longtail")
    hop = deepcopy(doc["routePlan"][0])
    hop1, hop2 = deepcopy(hop), deepcopy(hop)
    hop1["swapInfo"].update(
        label="Meteora DLMM", inputMint=WARREN, outputMint=SOL, inAmount=str(amount)
    )
    hop2["swapInfo"].update(label="Raydium", inputMint=SOL, outputMint=USDC, outAmount=str(out_raw))
    for h in (hop1, hop2):
        h["percent"], h["bps"], h["usdValue"] = 100, 10000, out_usd
    doc.update(
        inputMint=WARREN,
        inAmount=str(amount),
        outAmount=str(out_raw),
        otherAmountThreshold=str(out_raw),
        routePlan=[hop1, hop2],
        inUsdValue=in_usd,
        outUsdValue=out_usd,
        swapUsdValue=out_usd,
        priceImpact=-6.0,
        priceImpactPct="-0.06",
        swapType="aggregator",
        router="metis",
        transaction=None,
        taker=None,
    )
    return doc


def market_row_from_detail(fx: Fixtures, coin_id: str) -> dict[str, Any]:
    """A /coins/markets row synthesised from a /coins/{id} recording."""
    d = fx.get(COINS[coin_id])
    md = d["market_data"]
    return {
        "id": d["id"],
        "symbol": d["symbol"],
        "name": d["name"],
        "image": d["image"]["large"],
        "current_price": md["current_price"]["usd"],
        "market_cap": md["market_cap"]["usd"],
        "market_cap_rank": d.get("market_cap_rank"),
        "fully_diluted_valuation": (md.get("fully_diluted_valuation") or {}).get("usd"),
        "total_volume": md["total_volume"]["usd"],
        "price_change_percentage_24h": md.get("price_change_percentage_24h"),
        "price_change_percentage_24h_in_currency": md.get("price_change_percentage_24h"),
        "price_change_percentage_7d_in_currency": md.get("price_change_percentage_7d"),
    }


def all_market_rows(fx: Fixtures) -> list[dict[str, Any]]:
    rows = {r["id"]: r for r in fx.get("coins_markets_solana_ecosystem")}
    rows.update({r["id"]: r for r in fx.get("coins_markets_ids")})
    for cid in ("jupiter-exchange-solana", "bonk"):
        rows[cid] = market_row_from_detail(fx, cid)
    return sorted(rows.values(), key=lambda r: r.get("market_cap_rank") or 10**9)


def pool_index(fx: Fixtures) -> dict[str, dict[str, Any]]:
    """Every pool object found in any recording, keyed by address."""
    index: dict[str, dict[str, Any]] = {}
    names = [
        "onchain_pool",
        "onchain_token_pools_sol",
        "onchain_token_pools_onchain_only",
        "onchain_trending_pools",
        "onchain_trending_pools_include",
        "onchain_search_pools_bonk",
        "onchain_token_sol_top_pools",
        "onchain_tokens_multi_top_pools",
    ]
    for name in names:
        doc = fx.get(name)
        items = doc.get("data")
        items = items if isinstance(items, list) else [items]
        for item in [*items, *doc.get("included", [])]:
            if isinstance(item, dict) and item.get("type") == "pool":
                index.setdefault(item["id"].split("_", 1)[1], item)
    return index


def route(fx: Fixtures, path: str, query: dict[str, list[str]]) -> Any:
    q = {k: v[0] for k, v in query.items()}
    parts = [p for p in path.split("/") if p]

    if path == "/ping":
        return fx.get("ping")
    if path == "/coins/list":
        return fx.get("coins_list_include_platform")
    if path == "/coins/markets":
        rows = all_market_rows(fx)
        if "ids" in q:
            wanted = set(q["ids"].split(","))
            return [r for r in rows if r["id"] in wanted]
        return rows
    if parts[:1] == ["coins"] and len(parts) == 2 and parts[1] in COINS:
        return fx.get(COINS[parts[1]])
    if parts[:1] == ["coins"] and len(parts) == 3 and parts[2] == "market_chart":
        if parts[1] not in COINS:
            raise NotFound(path)
        if q.get("interval") == "daily":
            return fx.get(DAILY_CHART[parts[1]])
        days = q.get("days", "7")
        if days not in {"1", "7", "30", "90", "365"}:
            raise NotFound(path)
        return fx.get(f"market_chart_solana_{days}d" if days != "1" else "market_chart_solana_1d")
    if path == "/search":
        return fx.get("search_jup")
    if path == "/onchain/search/pools":
        return fx.get("onchain_search_pools_bonk")

    if parts[:2] == ["onchain", "wallets"] and len(parts) == 4 and parts[3] == "pnl":
        return fx.get("wallet_pnl_0")
    if not path.startswith(NET):
        raise NotFound(path)
    rest = [p for p in path[len(NET) :].split("/") if p]
    if rest == ["trending_pools"]:
        return fx.get("onchain_trending_pools")
    if rest[:2] == ["tokens", "multi"] and len(rest) == 3:
        docs = [fx.get(TOKENS[m][0]) for m in rest[2].split(",") if m in TOKENS]
        return {
            "data": [d["data"] for d in docs],
            "included": [i for d in docs for i in d.get("included", [])],
        }
    if rest[:1] == ["wallets"] and len(rest) == 3 and rest[2] == "trades":
        return wallet_trades_doc(fx, rest[1])
    if rest[:1] == ["tokens"] and len(rest) == 3 and rest[2] in WALLET_TOKEN_DOCS:
        if rest[1] == SOL and rest[2] == "top_traders":
            raise NotFound(path)  # the real API 404s for wrapped SOL
        return fx.get(WALLET_TOKEN_DOCS[rest[2]])
    if rest[:1] == ["tokens"] and len(rest) >= 2:
        mint = rest[1]
        if mint not in TOKENS:
            raise NotFound(path)
        if len(rest) == 2:
            return fx.get(TOKENS[mint][0])
        if rest[2] == "pools":
            return fx.get(TOKENS[mint][1])
        if rest[2] == "info" and mint in INFO:
            return fx.get(INFO[mint])
        if rest[2] == "trades":
            # The recording is of SOL trades; re-point it at the requested mint so the trades
            # belong to that token (trades of other tokens are dropped when normalised).
            doc = fx.get("onchain_token_trades_sol")
            return doc if mint == SOL else json.loads(json.dumps(doc).replace(SOL, mint))
        raise NotFound(path)
    if rest[:1] == ["pools"] and len(rest) >= 2:
        if len(rest) == 2 and q.get("include_composition") == "true":
            if rest[1] == "3xwCGDWimy9xYBiWBbjwfhsSMsVbVdGMFeapBBbve391":  # Warren's raydium pool
                return fx.get("onchain_pool_composition_raydium")
            return fx.get("onchain_pool_composition_longtail")
        pools = pool_index(fx)
        if rest[1] not in pools:
            raise NotFound(path)
        if len(rest) == 2:
            doc = fx.get("onchain_pool")
            if doc["data"]["id"].endswith(rest[1]):
                return doc
            return {"data": pools[rest[1]]}
        if len(rest) == 4 and rest[2] == "ohlcv":
            if rest[3] == "hour":
                return fx.get("onchain_pool_ohlcv_hour")
            if rest[3] == "day":
                return fx.get("onchain_pool_ohlcv_day")
    raise NotFound(path)


def make_handler(fx: Fixtures) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, body: Any) -> None:
            raw = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:
            url = urlparse(self.path)
            if url.path == "/__control/mode":
                self._send(200, STATE)
                return
            is_jupiter = url.path == JUPITER_ORDER
            if not is_jupiter and not url.path.startswith(PREFIX):
                self._send(404, {"error": "not found"})
                return
            if STATE["mode"] == "fail":
                self._send(500, {"error": "stub in fail mode"})
                return
            try:
                if is_jupiter:
                    q = {k: v[0] for k, v in parse_qs(url.query).items()}
                    self._send(200, jupiter_quote(fx, q))
                    return
                self._send(200, route(fx, url.path[len(PREFIX) :], parse_qs(url.query)))
            except NotFound:
                self._send(400 if is_jupiter else 404, {"error": "not found"})

        def do_POST(self) -> None:
            if urlparse(self.path).path != "/__control/mode":
                self._send(404, {"error": "not found"})
                return
            length = int(self.headers.get("Content-Length") or 0)
            try:
                mode = json.loads(self.rfile.read(length) or b"{}").get("mode")
            except (ValueError, AttributeError):
                mode = None
            if mode not in ("ok", "fail"):
                self._send(400, {"error": "mode must be ok or fail"})
                return
            STATE["mode"] = mode
            self._send(200, STATE)

        def log_message(self, format: str, *args: Any) -> None:
            sys.stderr.write(
                f"stub {self.command} {self.path} -> {args[1] if len(args) > 1 else ''}\n"
            )

    return Handler


def main() -> None:
    here = Path(__file__).parent
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=9010)
    ap.add_argument("--fixtures", type=Path, default=here / "fixtures" / "coingecko")
    args = ap.parse_args()
    server = ThreadingHTTPServer(("0.0.0.0", args.port), make_handler(Fixtures(args.fixtures)))
    print(f"stub CoinGecko listening on :{args.port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
