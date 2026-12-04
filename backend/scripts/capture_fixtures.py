# /// script
# requires-python = ">=3.12"
# dependencies = ["httpx"]
# ///
"""CoinGecko endpoint spike (Task 0.1).

Usage:
    uv run backend/scripts/capture_fixtures.py            # capture fixtures (~80 calls)
    uv run backend/scripts/capture_fixtures.py burst      # ~520 /ping calls, rate-limit test
    uv run backend/scripts/capture_fixtures.py intel      # Task 0 capability spike (<40 CG calls, 3 Jupiter calls)

Reads COINGECKO_API_KEY from backend/.env (parsed by hand). The key is never
printed or written: every saved/printed string is scrubbed.
"""
from __future__ import annotations

import asyncio
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures" / "coingecko"
BASE = "https://pro-api.coingecko.com/api/v3"
SOL_MINT = "So11111111111111111111111111111111111111112"


def load_key() -> str:
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("COINGECKO_API_KEY="):
            return line.split("=", 1)[1].strip().strip("'\"")
    raise SystemExit("COINGECKO_API_KEY missing in backend/.env")


KEY = load_key()


def scrub(text: str) -> str:
    return text.replace(KEY, "<REDACTED>")


def trim(o, limit=5):
    """Trim every list to `limit` items, keeping key structure."""
    if isinstance(o, list):
        return [trim(x, limit) for x in o[:limit]]
    if isinstance(o, dict):
        return {k: trim(v, limit) for k, v in o.items()}
    return o


def save(name: str, obj, limit: int | None = 5):
    FIX.mkdir(parents=True, exist_ok=True)
    data = trim(obj, limit) if limit else obj
    (FIX / f"{name}.json").write_text(
        scrub(json.dumps(data, indent=1, ensure_ascii=False)), encoding="utf-8"
    )


def shape(o, path="$", out=None):
    """Key paths with observed types (first list element only)."""
    out = [] if out is None else out
    if isinstance(o, dict):
        for k, v in o.items():
            shape(v, f"{path}.{k}", out)
    elif isinstance(o, list):
        out.append(f"{path}: list[{len(o)}]")
        if o:
            shape(o[0], f"{path}[0]", out)
    else:
        out.append(f"{path}: {type(o).__name__} = {str(o)[:60]!r}")
    return out


class Api:
    def __init__(self):
        self.c = httpx.Client(headers={"x-cg-pro-api-key": KEY, "accept": "application/json"}, timeout=60)
        self.calls = 0
        self.headers_logged = False

    def get(self, path, params=None, name=None, limit=5, quiet=False):
        self.calls += 1
        r = self.c.get(BASE + path, params=params)
        try:
            body = r.json()
        except Exception:
            body = {"_nonjson": scrub(r.text[:500])}
        hdrs = {k: scrub(v) for k, v in r.headers.items()}
        shown = path if len(path) < 120 else path[:60] + "...<long>"
        print(f"\n=== {name or shown} -> HTTP {r.status_code} ({len(r.content)} bytes) path={shown} params={ {k: (v if len(str(v)) < 80 else '<long>') for k, v in (params or {}).items()} }")
        if r.status_code == 200:
            if name:
                save(name, body, limit)
            if not quiet:
                for line in shape(trim(body, 2))[:70]:
                    print("   ", scrub(line))
        else:
            print("    body:", scrub(json.dumps(body))[:400])
            if name:
                save(name, {"status": r.status_code, "body": body}, None)
        if not self.headers_logged:
            self.headers_logged = True
            print("    HEADERS:", json.dumps(hdrs, indent=1))
            (FIX / "_response_headers_sample.json").write_text(json.dumps(hdrs, indent=1), encoding="utf-8")
        time.sleep(0.15)
        return r.status_code, body, hdrs


def iso(ms):
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat()


def capture():
    FIX.mkdir(parents=True, exist_ok=True)
    api = Api()
    api.get("/ping", name="ping")

    # 1. registry
    st, coins, _ = api.get("/coins/list", {"include_platform": "true"}, name="tmp_coins_list", quiet=True)
    (FIX / "tmp_coins_list.json").unlink(missing_ok=True)
    sol_platform = {c["id"]: c["platforms"]["solana"] for c in coins if c.get("platforms", {}).get("solana")}
    mint_to_id = {m: i for i, m in sol_platform.items()}
    plat_keys: dict[str, int] = {}
    for c in coins:
        for k in c.get("platforms", {}):
            plat_keys[k] = plat_keys.get(k, 0) + 1
    print(f"REGISTRY total coins={len(coins)} with solana platform={len(sol_platform)} "
          f"platform keys={len(plat_keys)} sol-like keys={[k for k in plat_keys if 'sol' in k.lower()]}")
    subj = [c for c in coins if c["id"] in ("solana", "jupiter-exchange-solana", "bonk")]
    save("coins_list_include_platform", coins[:5] + subj, None)
    print("registry subjects:", subj)

    # 2. category markets
    st, mk, _ = api.get("/coins/markets", {"vs_currency": "usd", "category": "solana-ecosystem", "per_page": 100,
                                           "price_change_percentage": "24h,7d"},
                        name="coins_markets_solana_ecosystem")
    print("CATEGORY rows:", len(mk) if isinstance(mk, list) else mk)
    if st != 200 or not mk:
        api.get("/coins/categories/list", name="coins_categories_list")
        raise SystemExit("category failed")
    cat_ids = [m["id"] for m in mk]
    cat_mints = [sol_platform[i] for i in cat_ids if i in sol_platform]
    print("category rows with solana mint:", len(cat_mints))

    # 3. markets ids=50
    ids50 = cat_ids[:50]
    st, m50, _ = api.get("/coins/markets", {"vs_currency": "usd", "ids": ",".join(ids50)},
                         name="coins_markets_ids", quiet=True)
    print("IDS50 requested", len(ids50), "returned", len(m50) if isinstance(m50, list) else m50)

    # subjects
    jup = api.get("/coins/jupiter-exchange-solana", name="coins_id_jupiter",
                  params={"localization": "false", "tickers": "false", "community_data": "false",
                          "developer_data": "false"})[1]
    jup_mint = jup.get("platforms", {}).get("solana")
    bonk = api.get("/coins/bonk", name="coins_id_bonk", quiet=True,
                   params={"localization": "false", "tickers": "false"})[1]
    bonk_mint = bonk.get("platforms", {}).get("solana")
    print("JUP mint", jup_mint, "BONK mint", bonk_mint)
    api.get("/coins/solana", name="coins_id_solana", quiet=True,
            params={"localization": "false", "tickers": "false"})
    st, dflt, _ = api.get("/coins/jupiter-exchange-solana", quiet=True)
    print("coins/{id} default-params size keys:", list(dflt)[:40] if isinstance(dflt, dict) else dflt)

    # 4. multi batch size
    pool_pool = [SOL_MINT] + [m for m in cat_mints if m != SOL_MINT]
    pool_pool += [m for m in mint_to_id if m not in pool_pool][:200]
    print("address pool size:", len(pool_pool))

    def multi(n, name=None, quiet=True):
        addrs = pool_pool[:n]
        return api.get(f"/onchain/networks/solana/tokens/multi/{','.join(addrs)}", {"include": "top_pools"},
                       name=name, limit=5, quiet=quiet)

    s30, b30, _ = multi(30, "onchain_tokens_multi_top_pools", quiet=False)
    limit_ok = 30
    if s30 != 200:
        lo, hi = 1, 29
        while lo < hi:
            mid = (lo + hi + 1) // 2
            s, _, _ = multi(mid)
            if s == 200:
                lo = mid
            else:
                hi = mid - 1
        limit_ok = lo
        print("BISECT max ok =", limit_ok)
    else:
        print("MULTI 30: ok, data", len(b30.get("data", [])), "included", len(b30.get("included", [])))
        for n in (50, 51, 60, 100):
            s, b, _ = multi(n, name={51: "error_tokens_multi_over_limit"}.get(n))
            if s == 200:
                print(f"MULTI {n}: ok, data={len(b.get('data', []))} included={len(b.get('included', []))}")
                limit_ok = n
            else:
                print(f"MULTI {n}: FAIL {s}")
                if n not in (51,):
                    save(f"error_tokens_multi_{n}", {"status": s, "body": b}, None)
                break
    print("MULTI max accepted (of tested) =", limit_ok)
    if limit_ok >= 51:
        multi(limit_ok + 1, name="error_tokens_multi_over_limit")

    # 5. market_chart
    s, mc8, _ = api.get("/coins/solana/market_chart", {"vs_currency": "usd", "days": 8, "interval": "daily"},
                        name="market_chart_solana_8d_daily", limit=None, quiet=True)
    if s == 200:
        for k in ("prices", "market_caps", "total_volumes"):
            print(f"  {k}: n={len(mc8[k])}")
        print("  total_volumes ts:", [iso(p[0]) for p in mc8["total_volumes"]])
        print("  total_volumes val:", [p[1] for p in mc8["total_volumes"]])
        print("  now:", datetime.now(timezone.utc).isoformat())
    for coin in ("jupiter-exchange-solana", "bonk"):
        s, b, _ = api.get(f"/coins/{coin}/market_chart", {"vs_currency": "usd", "days": 8, "interval": "daily"},
                          name=f"market_chart_{coin}_8d_daily", limit=None, quiet=True)
        if s == 200:
            print(coin, "n", len(b["total_volumes"]), [iso(p[0]) for p in b["total_volumes"]][-3:])
    for d in (1, 7, 30, 90, 365):
        s, b, _ = api.get("/coins/solana/market_chart", {"vs_currency": "usd", "days": d},
                          name=f"market_chart_solana_{d}d", quiet=True)
        if s == 200:
            ts = [p[0] for p in b["prices"]]
            gaps = sorted({round((ts[i + 1] - ts[i]) / 60000) for i in range(len(ts) - 1)})
            print(f"  days={d}: n={len(ts)} gaps(min)={gaps[:6]} first={iso(ts[0])} last={iso(ts[-1])} "
                  f"mcaps={len(b['market_caps'])} vols={len(b['total_volumes'])}")
    api.get("/coins/solana/market_chart", {"days": 8}, name="error_market_chart_no_vs_currency")

    # 6. trending pools -> onchain-only mint
    s, tp, _ = api.get("/onchain/networks/solana/trending_pools", name="onchain_trending_pools", limit=5)
    only_mint = only_pool = None
    if s == 200:
        print("trending pools returned:", len(tp["data"]))
        for p in tp["data"]:
            base = p["relationships"]["base_token"]["data"]["id"].split("_", 1)[1]
            if base not in mint_to_id and base != SOL_MINT:
                only_mint, only_pool = base, p["attributes"]["address"]
                break
        print("ONCHAIN-ONLY mint:", only_mint, "pool:", only_pool,
              "in coins/list:", (only_mint in mint_to_id) if only_mint else None)
        api.get("/onchain/networks/solana/trending_pools", {"include": "base_token,dex"}, quiet=True,
                name="onchain_trending_pools_include")

    # 7. SOL pools -> pool address, token endpoints
    s, sp, _ = api.get(f"/onchain/networks/solana/tokens/{SOL_MINT}/pools", name="onchain_token_pools_sol")
    pool_addr = sp["data"][0]["attributes"]["address"] if s == 200 and sp["data"] else None
    print("SOL top pool:", pool_addr)
    api.get(f"/onchain/networks/solana/tokens/{SOL_MINT}", {"include": "top_pools"}, name="onchain_token_sol_top_pools")
    for label, mint in (("jup", jup_mint), ("bonk", bonk_mint), ("onchain_only", only_mint)):
        if mint:
            api.get(f"/onchain/networks/solana/tokens/{mint}", name=f"onchain_token_{label}", quiet=(label != "onchain_only"))
            api.get(f"/onchain/networks/solana/tokens/{mint}/info", name=f"onchain_token_info_{label}",
                    quiet=(label != "onchain_only"))
    if only_mint:
        api.get(f"/onchain/networks/solana/tokens/{only_mint}/pools", name="onchain_token_pools_onchain_only", quiet=True)

    # 8. OHLCV
    for label, mint in (("sol", SOL_MINT), ("onchain_only", only_mint)):
        if not mint:
            continue
        s, b, _ = api.get(f"/onchain/networks/solana/tokens/{mint}/ohlcv/day", {"limit": 10},
                          name=f"onchain_token_ohlcv_day_{label}")
        if s == 200:
            lst = b["data"]["attributes"]["ohlcv_list"]
            print("  token ohlcv day:", [(iso(c[0] * 1000), c[5]) for c in lst[:3]], "n", len(lst))
    if pool_addr:
        api.get(f"/onchain/networks/solana/pools/{pool_addr}/ohlcv/day", {"limit": 10}, name="onchain_pool_ohlcv_day")
        api.get(f"/onchain/networks/solana/pools/{pool_addr}", name="onchain_pool")
        api.get(f"/onchain/networks/solana/pools/{pool_addr}", {"include": "base_token,quote_token,dex"},
                name="onchain_pool_include", quiet=True)
        s, b, _ = api.get(f"/onchain/networks/solana/pools/{pool_addr}/ohlcv/hour",
                          {"aggregate": 1, "limit": 100, "currency": "usd"}, name="onchain_pool_ohlcv_hour")
        if s == 200:
            lst = b["data"]["attributes"]["ohlcv_list"]
            print("  hour candles:", len(lst), iso(lst[0][0] * 1000), iso(lst[-1][0] * 1000), "meta", b.get("meta"))
        api.get(f"/onchain/networks/solana/pools/{pool_addr}/ohlcv/hour", {"aggregate": 4, "limit": 5}, quiet=True,
                name="onchain_pool_ohlcv_hour_agg4")
        s, b, _ = api.get(f"/onchain/networks/solana/pools/{pool_addr}/ohlcv/hour", {"limit": 1000}, quiet=True)
        if s == 200:
            print("  hour limit=1000 ->", len(b["data"]["attributes"]["ohlcv_list"]))
        api.get(f"/onchain/networks/solana/pools/{pool_addr}/trades", name="onchain_pool_trades")
    api.get(f"/onchain/networks/solana/tokens/{SOL_MINT}/trades", name="onchain_token_trades_sol")

    # 9. search
    api.get("/search", {"query": "jup"}, name="search_jup")
    api.get("/onchain/search/pools", {"query": "bonk", "network": "solana"}, name="onchain_search_pools_bonk")

    print("\nSUMMARY: calls used in capture =", api.calls)
    print("subject mints:", {"SOL": SOL_MINT, "JUP": jup_mint, "BONK": bonk_mint, "ONCHAIN_ONLY": only_mint,
                             "POOL": pool_addr})


async def burst(total=520, conc=20, stop_after=10):
    FIX.mkdir(parents=True, exist_ok=True)
    sem = asyncio.Semaphore(conc)
    res: dict = {"200": 0, "429": 0, "other": {}}
    first429: dict = {}
    t0 = time.time()
    sent = 0
    stop = asyncio.Event()
    async with httpx.AsyncClient(headers={"x-cg-pro-api-key": KEY}, timeout=30) as c:
        async def one(_i):
            nonlocal sent
            async with sem:
                if stop.is_set():
                    return
                sent += 1
                r = await c.get(BASE + "/ping")
                if r.status_code == 200:
                    res["200"] += 1
                elif r.status_code == 429:
                    res["429"] += 1
                    if not first429:
                        try:
                            body = r.json()
                        except Exception:
                            body = scrub(r.text[:500])
                        first429.update(
                            at_request=sent, elapsed_s=round(time.time() - t0, 2), status=429, body=body,
                            headers={k: scrub(v) for k, v in r.headers.items()})
                    if res["429"] >= stop_after:
                        stop.set()
                else:
                    res["other"][str(r.status_code)] = res["other"].get(str(r.status_code), 0) + 1

        await asyncio.gather(*(one(i) for i in range(total)))
    el = round(time.time() - t0, 2)
    print("BURST sent", sent, "elapsed_s", el, "results", res)
    print("FIRST 429:", scrub(json.dumps(first429, indent=1, default=str)))
    if first429:
        save("error_429_ping", {"status": 429, "body": first429["body"], "headers": first429["headers"],
                                "after_requests": first429["at_request"]}, None)
    (FIX / "_burst_summary.json").write_text(
        scrub(json.dumps({"sent": sent, "elapsed_s": el, "results": res, "concurrency": conc}, indent=1)),
        encoding="utf-8")


def load_env(name: str) -> str:
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith(name + "="):
            return line.split("=", 1)[1].strip().strip("'\"")
    raise SystemExit(f"{name} missing in backend/.env")


JUP_DIR = ROOT / "tests" / "fixtures" / "jupiter"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
OC = "/onchain/networks/solana"


def intel():
    """Task 0 spike: wallet intelligence + pool composition + Jupiter quote. Writes a call log
    (status + latency, no secrets) to fixtures/coingecko/_intel_capture_log.json."""
    jup_key = load_env("JUPITER_API_KEY")
    log: list[dict] = []
    cg = httpx.Client(headers={"x-cg-pro-api-key": KEY, "accept": "application/json"}, timeout=60)

    def secrets_scrub(t: str) -> str:
        return scrub(t).replace(jup_key, "<REDACTED>")

    def call(client, base, path, params, name, limit, dest, label):
        t = time.perf_counter()
        r = client.get(base + path, params=params)
        ms = round((time.perf_counter() - t) * 1000)
        try:
            body = r.json()
        except Exception:
            body = {"_nonjson": secrets_scrub(r.text[:500])}
        log.append({"call": label, "name": name, "status": r.status_code, "latency_ms": ms, "bytes": len(r.content)})
        print(f"{label} -> {r.status_code} {ms}ms {len(r.content)}B")
        if name:
            dest.mkdir(parents=True, exist_ok=True)
            data = body if r.status_code == 200 else {"status": r.status_code, "body": body}
            if r.status_code == 200 and limit:
                data = trim(data, limit)
            (dest / f"{name}.json").write_text(
                secrets_scrub(json.dumps(data, indent=1, ensure_ascii=False)), encoding="utf-8")
        time.sleep(0.2)
        return r.status_code, body

    def g(path, params=None, name=None, limit=10):
        return call(cg, BASE, path, params, name, limit, FIX, "CG " + path.replace(OC, "")[:70])

    # 1. long-tail token: rank ~40-60 with a Solana mint
    _, mk = g("/coins/markets", {"vs_currency": "usd", "category": "solana-ecosystem", "per_page": 100})
    _, cl = g("/coins/list", {"include_platform": "true"})
    plat = {c["id"]: c["platforms"]["solana"] for c in cl if c.get("platforms", {}).get("solana")}
    cands = [(i, m) for i, m in enumerate(mk) if 38 <= i <= 70 and m["id"] in plat and m["id"] not in ("solana",)]
    print("candidates:", [(i, m["id"], m.get("market_cap_rank")) for i, m in cands[:8]])
    lt = None
    for i, m in cands[:5]:
        mint = plat[m["id"]]
        st, body = g(f"{OC}/tokens/{mint}/top_traders", {"traders": 20, "include_address_label": "true"})
        if st == 200 and body.get("data"):
            lt = (i, m, mint, body)
            save("onchain_token_top_traders_longtail", body, 10)
            break
    if not lt:
        raise SystemExit("no long-tail token returned top_traders")
    i, m, mint, tt = lt
    print("LONGTAIL", m["id"], mint, "list idx", i, "rank", m.get("market_cap_rank"))
    (FIX / "_intel_longtail.json").write_text(json.dumps(
        {"coingecko_id": m["id"], "symbol": m["symbol"], "mint": mint, "category_index": i,
         "market_cap_rank": m.get("market_cap_rank")}, indent=1), encoding="utf-8")

    # 2. token endpoints
    JUP = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"
    g(f"{OC}/tokens/{mint}/top_holders", {"holders": 40, "include_pnl_details": "true"}, "onchain_token_top_holders_longtail")
    _, tr = g(f"{OC}/tokens/{mint}/trades", None, "onchain_token_trades_longtail")
    _, pools = g(f"{OC}/tokens/{mint}/pools", None, "onchain_token_pools_longtail")
    _, tok = g(f"{OC}/tokens/{mint}", None, "onchain_token_longtail")
    g(f"{OC}/tokens/{SOL_MINT}/top_traders", {"traders": 20}, "error_or_ok_top_traders_sol")
    g(f"{OC}/tokens/{JUP}/top_traders", {"traders": 20, "include_address_label": "true"}, "onchain_token_top_traders_jup")
    g(f"{OC}/tokens/{JUP}/top_holders", {"holders": 20, "include_pnl_details": "true"}, "onchain_token_top_holders_jup")

    # 3. wallets: from trades, then top_traders
    wallets: list[str] = []
    for t in (tr.get("data") or []):
        a = t.get("attributes", {}).get("tx_from_address")
        if a and a not in wallets:
            wallets.append(a)
    ttw = []
    attrs = (tt.get("data") or {}).get("attributes") or {}
    for t in attrs.get("traders", []):
        if t.get("address"):
            ttw.append(t["address"])
    print("wallets from trades:", len(wallets), "from top_traders:", len(ttw))
    pick = (ttw[:1] + wallets[:1]) or wallets[:2]
    for n, w in enumerate(pick):
        g(f"{OC}/wallets/{w}/trades", None, f"wallet_trades_{n}")
        g(f"/onchain/wallets/{w}/pnl", {"networks": "solana"}, f"wallet_pnl_{n}")

    # 4. pool composition
    def pool_addrs(body):
        return [p["attributes"]["address"] for p in (body.get("data") or [])]
    lp = pool_addrs(pools)[:1]
    for a in lp:
        g(f"{OC}/pools/{a}", {"include": "dex,base_token,quote_token", "include_composition": "true"}, "onchain_pool_composition_longtail")
    _, jp = g(f"{OC}/tokens/{JUP}/pools", None, "onchain_token_pools_jup")
    for a in pool_addrs(jp)[:1]:
        g(f"{OC}/pools/{a}", {"include": "dex", "include_composition": "true"}, "onchain_pool_composition_jup")
    sp = json.loads((FIX / "onchain_token_pools_sol.json").read_text(encoding="utf-8"))
    for a in pool_addrs(sp)[:1]:
        g(f"{OC}/pools/{a}", {"include": "dex", "include_composition": "true"}, "onchain_pool_composition_sol")

    # 5. dex id census: one multi call over up to 30 core mints
    mints = [plat[x["id"]] for x in mk if x["id"] in plat][:30]
    _, mb = g(f"{OC}/tokens/multi/{','.join(mints)}", {"include": "top_pools"}, None)
    census: dict[str, dict] = {}
    for p in (mb.get("included") or []):
        a = p.get("attributes", {})
        d = p.get("relationships", {}).get("dex", {}).get("data", {}).get("id")
        c = census.setdefault(d, {"pools": 0, "fee_populated": 0, "fee_values": set(), "example_pool": a.get("address"),
                                  "example_name": a.get("name")})
        c["pools"] += 1
        if a.get("pool_fee_percentage") is not None:
            c["fee_populated"] += 1
            c["fee_values"].add(str(a["pool_fee_percentage"]))
    for c in census.values():
        c["fee_values"] = sorted(c["fee_values"])
    (FIX / "_intel_dex_census.json").write_text(json.dumps(census, indent=1), encoding="utf-8")
    print("DEX CENSUS", json.dumps(census))

    # 6. Jupiter quote-only
    price = float((tok.get("data", {}).get("attributes", {}) or {}).get("price_usd") or 0)
    dec = int((tok.get("data", {}).get("attributes", {}) or {}).get("decimals") or 6)
    amt = int(1000 / price * 10 ** dec) if price else 0
    jc = httpx.Client(headers={"x-api-key": jup_key, "accept": "application/json"}, timeout=30)
    j = lambda path, p, name, label: call(jc, "https://api.jup.ag", path, p, name, None, JUP_DIR, label)
    j("/swap/v2/order", {"inputMint": mint, "outputMint": USDC, "amount": amt}, "quote_v2_order_longtail", "JUP v2/order longtail")
    j("/swap/v1/quote", {"inputMint": mint, "outputMint": USDC, "amount": amt, "slippageBps": 50}, "quote_v1_longtail", "JUP v1/quote longtail")
    jdec, jprice = 6, float(((json.loads((FIX / "onchain_token_jup.json").read_text(encoding="utf-8")).get("data") or {}).get("attributes") or {}).get("price_usd") or 0)
    j("/swap/v2/order", {"inputMint": JUP, "outputMint": USDC, "amount": int(1000 / jprice * 10 ** jdec) if jprice else 0}, "quote_v2_order_jup", "JUP v2/order JUP")

    (FIX / "_intel_capture_log.json").write_text(json.dumps(log, indent=1), encoding="utf-8")
    cgn = sum(1 for x in log if x["call"].startswith("CG"))
    print("CG calls:", cgn, "Jupiter calls:", len(log) - cgn)
    # leak check across saved fixtures
    for d in (FIX, JUP_DIR):
        for f in d.glob("*.json"):
            t = f.read_text(encoding="utf-8")
            assert KEY not in t and jup_key not in t, f"key leaked in {f.name}"
    print("key leak check passed")


def intel_extra():
    """Follow-up (2 calls): pool composition for a `raydium` (AMM v4/CPMM) and a `pumpswap` pool."""
    cg = httpx.Client(headers={"x-cg-pro-api-key": KEY, "accept": "application/json"}, timeout=60)
    for name, addr in (("raydium", "3xwCGDWimy9xYBiWBbjwfhsSMsVbVdGMFeapBBbve391"),
                       ("pumpswap", "Fe7bpDYCs74GqiCUF14HwgUMToPKV1d9mDYVX5BTohFr")):
        t = time.perf_counter()
        r = cg.get(f"{BASE}{OC}/pools/{addr}", params={"include": "dex", "include_composition": "true"})
        print(name, r.status_code, round((time.perf_counter() - t) * 1000), "ms")
        save(f"onchain_pool_composition_{name}", r.json(), 10)
        a = r.json()["data"]["attributes"]
        print({k: a.get(k) for k in ("name", "pool_fee_percentage", "base_token_balance", "quote_token_balance")})


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "capture"
    if cmd == "intel-extra":
        intel_extra()
    elif cmd == "intel":
        intel()
    elif cmd == "burst":
        asyncio.run(burst())
    else:
        capture()
