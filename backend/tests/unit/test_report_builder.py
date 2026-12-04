import json
import re
from datetime import UTC, datetime, timedelta

import pytest
import respx

from app.domain.schemas import (
    AmmDepth,
    BundleTrade,
    DepthPool,
    DepthRow,
    HolderRow,
    HolderSummary,
    MarketQuote,
    Metric,
    OnchainStats,
    PoolRow,
    ReportPayload,
    RouteDepth,
    Series,
    Statement,
    TokenBundle,
    TokenContext,
    TokenDepth,
    TokenDetail,
    TokenLinks,
    TokenMeta,
    TokenWallets,
    TraderRow,
    TraderSummary,
    WalletFlow,
    to_top_pool,
)
from app.insights.depth import depth_read
from app.insights.token import token_read
from app.insights.wallets import wallet_read
from app.reports.builder import build_token_report
from app.reports.narrative import advice_words, fmt_fraction_pct, fmt_pct, fmt_usd
from app.services.indicators import liquidity_summary
from tests.support import WSOL, mint

GEN = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
T_DETAIL = datetime(2026, 12, 9, 11, 59, tzinfo=UTC)
T_CHART = datetime(2026, 12, 9, 11, 40, tzinfo=UTC)  # the oldest component
T_POOLS = datetime(2026, 12, 9, 11, 50, tzinfo=UTC)
JUP = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"


def pools() -> list[PoolRow]:
    return [
        PoolRow(
            address=f"pool{i}",
            name=f"JUP / SOL {i}",
            dex="raydium",
            reserve_usd=r,
            volume_24h_usd=1e6 / (i + 1),
            buys_24h=100 + i,
            sells_24h=90 + i,
        )
        for i, r in enumerate([463.0e3, 300.0e3, 237.0e3])
    ]


def chart(first: float = 0.30, last: float = 0.24) -> Series:
    return Series(
        prices=[(1_000, first), (2_000, 0.27), (3_000, last)],
        volumes=[(1_000, 1.0)],
        source="coingecko_market_chart",
        as_of=T_CHART,
    )


def listed_bundle() -> TokenBundle:
    ps = pools()
    summary = liquidity_summary(ps)
    meta = TokenMeta(mint=JUP, coingecko_id="jupiter-exchange-solana", symbol="JUP", name="Jupiter")
    top = to_top_pool(ps[0])
    indicators = {
        "volume_vs_median": Metric(value=-0.21, source="coingecko_aggregate"),
        "dex_volume_to_liquidity": Metric(value=0.33, source="onchain"),
        "top_pool_share": Metric(value=summary.top_pool_share if summary else None),
        "buy_sell_ratio": Metric(value=1.12, source="onchain"),
    }
    detail = TokenDetail(
        meta=meta,
        market=MarketQuote(
            coingecko_id="jupiter-exchange-solana",
            price_usd=0.2385,
            market_cap_usd=7.5e8,
            market_cap_rank=80,
            volume_24h_usd=38.1e6,
            change_24h_pct=1.5,
            change_7d_pct=-4.2,
        ),
        onchain=OnchainStats(
            price_usd=0.2384, volume_24h_usd=3.5e6, liquidity_usd=1.0e6, top_pool=top
        ),
        indicators=indicators,
        liquidity=summary,
        links=TokenLinks(),
        as_of=T_DETAIL,
    )
    return TokenBundle(
        meta=meta,
        detail=detail,
        chart_30d=chart(),
        pools=ps,
        indicators=indicators,
        components_as_of={"token_detail": T_DETAIL, "price_chart_30d": T_CHART, "pools": T_POOLS},
        sources={"market": "CoinGecko", "onchain": "GeckoTerminal (CoinGecko API)"},
    )


def onchain_only_bundle() -> TokenBundle:
    ps = pools()
    summary = liquidity_summary(ps)
    meta = TokenMeta(mint=mint(7), symbol="WARREN", name="Warren")
    indicators = {
        "volume_vs_median": Metric(reason="baseline_too_low", source="onchain_top_pool"),
        "dex_volume_to_liquidity": Metric(value=0.5, source="onchain"),
        "top_pool_share": Metric(value=summary.top_pool_share if summary else None),
        "buy_sell_ratio": Metric(value=0.8, source="onchain"),
    }
    detail = TokenDetail(
        meta=meta,
        onchain=OnchainStats(price_usd=0.0000123, volume_24h_usd=2e6, liquidity_usd=9e5),
        indicators=indicators,
        liquidity=summary,
        links=TokenLinks(),
        notices=["Market-cap data not available from CoinGecko"],
        as_of=T_DETAIL,
    )
    return TokenBundle(
        meta=meta,
        detail=detail,
        chart_30d=Series(
            prices=[(1, 0.00001), (2, 0.0000123)],
            volumes=[],
            source="onchain_pool_ohlcv",
            as_of=T_CHART,
        ),
        pools=ps,
        indicators=indicators,
        components_as_of={"token_detail": T_DETAIL, "price_chart_30d": T_CHART, "pools": T_POOLS},
        sources={"onchain": "GeckoTerminal (CoinGecko API)"},
    )


def sol_bundle() -> TokenBundle:
    meta = TokenMeta(mint=WSOL, coingecko_id="solana", symbol="SOL", name="Solana")
    nm = Metric(reason="not_meaningful_for_base_asset", source="onchain")
    indicators = {
        "volume_vs_median": Metric(value=0.1, source="coingecko_aggregate"),
        "dex_volume_to_liquidity": nm,
        "top_pool_share": nm,
        "buy_sell_ratio": nm,
    }
    detail = TokenDetail(
        meta=meta,
        market=MarketQuote(
            coingecko_id="solana",
            price_usd=140.0,
            market_cap_usd=7e10,
            market_cap_rank=5,
            volume_24h_usd=3e9,
            change_24h_pct=-1.0,
            change_7d_pct=2.0,
        ),
        onchain=OnchainStats(price_usd=140.0, volume_24h_usd=1e9),
        indicators=indicators,
        notices=[
            "On-chain liquidity is not meaningful for SOL, the base asset of most Solana pools"
        ],
        links=TokenLinks(),
        as_of=T_DETAIL,
    )
    return TokenBundle(
        meta=meta,
        detail=detail,
        chart_30d=chart(100.0, 140.0),
        pools=[],
        indicators=indicators,
        components_as_of={"token_detail": T_DETAIL, "price_chart_30d": T_CHART},
        sources={"market": "CoinGecko"},
    )


def all_texts(p: ReportPayload) -> list[str]:
    return [s.text for sec in p.sections for s in sec.statements]


def build(b: TokenBundle) -> ReportPayload:
    return build_token_report(b, generated_at=GEN)


def test_builder_is_pure() -> None:
    bundle = listed_bundle()
    with respx.mock(assert_all_called=False):  # no routes: any network call fails
        a = build(bundle)
        b = build(bundle)
    assert a.model_dump_json() == b.model_dump_json()
    assert a.generated_at == GEN


def test_every_fact_refs_resolve_to_payload_values() -> None:
    for bundle in (listed_bundle(), onchain_only_bundle(), sol_bundle()):
        p = build(bundle)
        for sec in p.sections:
            for st in sec.statements:
                assert set(st.refs) <= set(p.values), (sec.id, st)
                if st.kind == "fact" and sec.id != "notes" and st.refs == []:
                    # only the market-cap notice is a fact without numbers outside the notes
                    assert "CoinGecko" in st.text or "SOL" in st.text
    facts = [
        s for sec in build(listed_bundle()).sections for s in sec.statements if s.kind == "fact"
    ]
    assert any(s.refs for s in facts)


def test_no_analysis_without_supporting_fact() -> None:
    for bundle in (listed_bundle(), onchain_only_bundle(), sol_bundle()):
        p = build(bundle)
        statements = [s for sec in p.sections for s in sec.statements]
        fact_refs = {r for s in statements if s.kind == "fact" for r in s.refs}
        analyses = [s for s in statements if s.kind == "analysis"]
        for a in analyses:
            assert a.refs and set(a.refs) & fact_refs, a
    assert any(
        s.kind == "analysis" for sec in build(listed_bundle()).sections for s in sec.statements
    )


def test_data_as_of_is_oldest_component() -> None:
    p = build(listed_bundle())
    assert p.data_as_of == T_CHART == min(p.components_as_of.values())
    assert [s.id for s in p.sections] == [
        "market",
        "liquidity",
        "performance",
        "activity",
        "evidence",
        "notes",
    ]
    assert p.methodology_version == "1.3" and p.schema_version == 3
    table = p.sections[1].table
    assert table is not None and len(table.rows) <= 10 and len(table.rows) == 3


def test_report_handles_missing_market_data() -> None:
    b = listed_bundle()
    assert b.detail is not None
    b = b.model_copy(
        update={
            "detail": b.detail.model_copy(update={"market": None}),
            "chart_30d": None,
            "unavailable": {"price_chart_30d": "data_unavailable"},
            "components_as_of": {"token_detail": T_DETAIL, "pools": T_POOLS},
        }
    )
    p = build(b)
    market = p.sections[0].statements
    assert any("unavailable" in s.text for s in market)
    notes = " ".join(s.text for s in p.sections[-1].statements)
    assert "30-day price history could not be retrieved" in notes
    assert "change_30d_pct" not in p.values and "price_usd" not in p.values
    assert p.data_as_of == T_POOLS


def test_report_onchain_only_token() -> None:
    p = build(onchain_only_bundle())
    market = p.sections[0].statements
    assert (
        market[0].text == "Market-cap data not available from CoinGecko." and market[0].refs == []
    )
    assert any(
        "On-chain price is $1.23e-05" in s.text or "On-chain price" in s.text for s in market
    )
    assert any("24h on-chain DEX volume" in s.text and "GeckoTerminal" in s.text for s in market)
    notes = " ".join(s.text for s in p.sections[-1].statements)
    assert (
        "Volume versus 7-day median is not shown because the typical daily volume is below" in notes
    )
    assert p.subject.coingecko_id is None


def test_report_sol_base_asset_notes() -> None:
    p = build(sol_bundle())
    notes = " ".join(s.text for s in p.sections[-1].statements)
    assert notes.count("it is not meaningful for SOL") == 3
    activity = p.sections[3].statements
    assert {r for s in activity for r in s.refs} == {"volume_vs_median"}  # no on-chain analysis
    assert p.sections[2].table is None
    assert all("pool" not in s.text.lower() or "SOL" in s.text for s in p.sections[2].statements)


def test_report_text_has_no_advice_language() -> None:
    for bundle in (listed_bundle(), onchain_only_bundle(), sol_bundle()):
        p = build(bundle)
        assert advice_words([p.title, *all_texts(p)]) == []


def test_report_never_renders_nan_or_none() -> None:
    b = listed_bundle()
    assert b.detail is not None and b.detail.market is not None
    nasty = b.detail.market.model_copy(
        update={"price_usd": float("nan"), "change_7d_pct": float("inf"), "market_cap_usd": None}
    )
    bad_pools = [p.model_copy(update={"reserve_usd": float("nan")}) for p in b.pools[:1]]
    b = b.model_copy(
        update={"detail": b.detail.model_copy(update={"market": nasty}), "pools": bad_pools}
    )
    for bundle in (b, listed_bundle(), onchain_only_bundle(), sol_bundle()):
        p = build(bundle)
        blob = json.dumps(p.model_dump(mode="json"), allow_nan=False)  # raises on NaN/Infinity
        assert "NaN" not in blob and "Infinity" not in blob
        text = " ".join(all_texts(p))
        for bad in ("None", "nan", "NaN", "inf", "Infinity", "null"):
            assert not re.search(rf"\b{bad}\b", text), (bad, text)
        assert all(v is None or isinstance(v, str) or v == v for v in p.values.values())
    # generated_at is not read from the clock
    assert build_token_report(
        listed_bundle(), generated_at=GEN + timedelta(days=1)
    ).generated_at == (GEN + timedelta(days=1))


# -- summary section (schema 2) --------------------------------------------------------------


def read_bundle() -> TokenBundle:
    b = listed_bundle()
    assert b.detail is not None
    ctx = TokenContext(
        sol_change_24h_pct=-8.4,
        sol_change_7d_pct=-0.9,
        top_pool_volume_share=0.55,
        dex_volume_share=3.5e6 / 38.1e6,
    )
    read = token_read(
        symbol="JUP",
        market=b.detail.market,
        indicators=b.indicators,
        liquidity=b.detail.liquidity,
        context=ctx,
    )
    assert len(read) == 4
    detail = b.detail.model_copy(update={"read": read, "context": ctx})
    return b.model_copy(update={"detail": detail})


def test_summary_is_the_first_section_with_the_read() -> None:
    b = read_bundle()
    p = build(b)
    assert [s.id for s in p.sections] == [
        "summary",
        "market",
        "liquidity",
        "performance",
        "activity",
        "evidence",
        "notes",
    ]
    assert p.sections[0].heading == "Summary"
    assert b.detail is not None and p.sections[0].statements == b.detail.read
    assert p.schema_version == 3
    assert p.values["sol_change_24h_pct"] == -8.4
    assert p.values["top_pool_volume_share"] == 0.55
    statements = [s for sec in p.sections for s in sec.statements]
    fact_refs = {r for s in statements if s.kind == "fact" for r in s.refs}
    for st in statements:
        assert set(st.refs) <= set(p.values), st
        if st.kind == "analysis":
            assert set(st.refs) & fact_refs, st
    assert advice_words(all_texts(p)) == []
    assert build(b).model_dump_json() == p.model_dump_json()  # still pure


def test_summary_drops_sentences_whose_refs_are_missing() -> None:
    b = read_bundle()
    assert b.detail is not None
    stray = Statement(kind="analysis", text="Unbacked.", refs=["not_a_value"])
    detail = b.detail.model_copy(update={"read": [*b.detail.read, stray]})
    p = build(b.model_copy(update={"detail": detail}))
    assert "Unbacked." not in all_texts(p)
    assert len(p.sections[0].statements) == 4


def test_no_read_no_summary_and_old_payloads_still_load() -> None:
    p = build(listed_bundle())
    assert p.sections[0].id == "market"
    old = p.model_dump(mode="json")
    old["schema_version"] = 1
    assert ReportPayload.model_validate(old).schema_version == 1


def test_report_wording_matches_the_page() -> None:
    p = build(read_bundle())
    texts = all_texts(p)
    # the true minus sign everywhere, never a hyphen before a number
    assert not [t for t in texts if re.search(r"(^|[\s(])-\d", t)], texts
    assert any("−4.2%" in t for t in texts)
    by_id = {s.id: s for s in p.sections}
    liquidity = [s.text for s in by_id["liquidity"].statements]
    assert "The largest pool is JUP / SOL 0 on Raydium, with $463.0K in reserves." in liquidity
    # the pools section and the Summary state the same top-pool share the same way
    assert "Liquidity is spread across pools: the top pool holds 46% of on-chain liquidity." in (
        liquidity
    )
    assert any(t.startswith("46% of on-chain liquidity sits in one pool") for t in texts)
    activity = [s.text for s in by_id["activity"].statements]
    assert activity[:2] == [
        "24h volume is 0.8× its median day of the last 7 days (CoinGecko aggregate volume, all "
        "markets).",
        "Trading volume is about normal.",
    ]
    table = by_id["liquidity"].table
    assert table is not None and {row[1] for row in table.rows} == {"Raydium"}


def test_narrative_formatters_use_the_minus_sign() -> None:
    assert fmt_pct(-4.2, signed=True) == "−4.2%" and fmt_pct(-4.2) == "−4.2%"
    assert fmt_pct(4.2, signed=True) == "+4.2%"
    assert fmt_fraction_pct(-0.21, signed=True) == "−21%"
    assert fmt_usd(-1500.0) == "−$1.5K"


# -- v3: wallets, depth and evidence ---------------------------------------------------------

T_TRADES = datetime(2026, 12, 9, 11, 45, tzinfo=UTC)
TX = [f"tx{i}" + "a" * 40 for i in range(3)]
WALLETS = [mint(100 + i) for i in range(6)]


def evidence_bundle() -> TokenBundle:
    b = listed_bundle()
    flows = [
        WalletFlow(
            address=a, buys=3, sells=1, buy_usd=1000.0 * (i + 1), sell_usd=100.0, net_usd=900.0
        )
        for i, a in enumerate(WALLETS)
    ]
    activity = TraderSummary(
        trade_count=120,
        distinct_wallets=40,
        buyer_wallets=25,
        net_buyer_wallets=22,
        net_seller_wallets=18,
        total_buy_usd=50_000.0,
        total_sell_usd=40_000.0,
        top5_buy_share=0.62,
        window_start=T_TRADES - timedelta(minutes=30),
        window_end=T_TRADES,
        wallets=flows,
    )
    holders = HolderSummary(
        top10_pct=41.0,
        holders=[
            HolderRow(
                rank=i + 1,
                address=mint(200 + i),
                percentage=10.0 - i,
                explorer_url="https://solscan.io/account/x",
            )
            for i in range(10)
        ],
        last_updated_at=T_TRADES,
    )
    traders = [
        TraderRow(
            address=mint(300 + i),
            buys=5,
            sells=2,
            buy_usd=900.0,
            sell_usd=300.0,
            realized_pnl_usd=1e9,  # an outlier: must never reach a sentence
            explorer_url="https://solscan.io/account/x",
        )
        for i in range(7)
    ]
    wallets = TokenWallets(
        activity=activity,
        top_traders=traders,
        holders=holders,
        read=wallet_read(activity, holders),
        as_of=T_TRADES,
    )
    rows = [
        DepthRow(
            size_usd=s,
            amm=AmmDepth(status="ok", output_usd=s * 0.97, cost_pct=3.0 + s / 10_000),
            route=RouteDepth(
                status="ok", output_usd=s * 0.98, cost_pct=2.0, hops=2, quoted_at=T_TRADES
            ),
            difference_pts=-1.0,
        )
        for s in (1_000.0, 10_000.0)
    ]
    pool = DepthPool(
        address="pool0", dex="raydium", model="constant_product", fee=0.0025, fee_source="pool"
    )
    depth = TokenDepth(
        sizes_usd=[1_000.0, 10_000.0],
        rows=rows,
        pool=pool,
        read=depth_read(rows, pool),
        quoted_at=T_TRADES,
        as_of=T_TRADES,
    )
    trades = [
        BundleTrade(
            tx_hash=tx,
            wallet=WALLETS[i],
            kind="buy" if i % 2 == 0 else "sell",
            volume_usd=5000.0 - i,
            block_time=T_TRADES - timedelta(minutes=i),
            source="geckoterminal_trades",
        )
        for i, tx in enumerate(TX)
    ]
    return b.model_copy(
        update={
            "wallets": wallets,
            "depth": depth,
            "trades": trades,
            "components_as_of": {**b.components_as_of, "wallets": T_TRADES, "depth": T_TRADES},
        }
    )


def test_v3_every_wallet_statement_has_evidence() -> None:
    p = build(evidence_bundle())
    assert p.schema_version == 3
    ids = [s.id for s in p.sections]
    assert ids == [
        "market",
        "liquidity",
        "wallets",
        "performance",
        "activity",
        "evidence",
        "notes",
    ]
    known = {e.id for e in p.evidence}
    assert len(known) == len(p.evidence)  # ids are unique
    wallets = next(s for s in p.sections if s.id == "wallets")
    assert wallets.statements
    for st in wallets.statements:
        assert st.evidence, st
        assert set(st.evidence) <= known
    for sec in p.sections:
        for st in sec.statements:
            assert set(st.evidence) <= known, st
            assert set(st.refs) <= set(p.values), st
    assert {f"trade:{tx}" for tx in TX} <= known
    assert {e.kind for e in p.evidence} == {"trade", "wallet", "pool", "quote", "source"}
    assert all(e.source for e in p.evidence)
    # Every analysis is still backed by a fact that states the same number.
    statements = [s for sec in p.sections for s in sec.statements]
    fact_refs = {r for s in statements if s.kind == "fact" for r in s.refs}
    assert all(set(s.refs) & fact_refs for s in statements if s.kind == "analysis")


def test_v3_depth_states_both_costs_without_a_verdict() -> None:
    p = build(evidence_bundle())
    liq = next(s for s in p.sections if s.id == "liquidity")
    depth = [s for s in liq.statements if s.evidence]
    assert [s.evidence[0] for s in depth] == ["pool:pool0", "quote:10000"]
    assert "about 4.0%" in depth[0].text and "about 2.0%" in depth[1].text
    assert all(w not in s.text for s in depth for w in ("better", "worse", "cheaper", "gap"))
    assert p.values["depth_amm_cost_pct"] == 4.0 and p.values["depth_route_cost_pct"] == 2.0


def test_v3_pnl_never_in_statements_and_is_labelled_in_the_table() -> None:
    p = build(evidence_bundle())
    assert all("PnL" not in t and "1.0B" not in t for t in all_texts(p))
    wallets = next(s for s in p.sections if s.id == "wallets")
    assert wallets.table is not None and len(wallets.table.rows) == 5
    assert "CoinGecko realised PnL (USD)" in wallets.table.columns
    assert "1.0B" not in " ".join(s.text for s in wallets.statements)
    assert advice_words(all_texts(p)) == []
    notes = " ".join(s.text for s in p.sections[-1].statements)
    assert "Methodology version 1.3" in notes and "Jupiter" in notes
    assert "not part of reports" in notes  # tags are omitted, and the notes say so


def test_v3_builder_is_deterministic_and_degrades_without_wallets_or_depth() -> None:
    b = evidence_bundle()
    assert build(b).model_dump_json() == build(b).model_dump_json()
    bare = build(listed_bundle())
    assert "wallets" not in [s.id for s in bare.sections]
    only_depth = build(b.model_copy(update={"wallets": None, "trades": []}))
    assert "wallets" not in [s.id for s in only_depth.sections]
    failed = build(
        b.model_copy(
            update={
                "wallets": b.wallets.model_copy(  # type: ignore[union-attr]
                    update={
                        "activity": None,
                        "top_traders": [],
                        "holders": None,
                        "read": [],
                        "unavailable": {
                            "activity": "data_unavailable",
                            "top_traders": "not_supported_for_token",
                        },
                    }
                ),
                "trades": [],
            }
        )
    )
    assert "wallets" not in [s.id for s in failed.sections]
    notes = " ".join(s.text for s in failed.sections[-1].statements)
    assert "Recent wallet activity could not be retrieved" in notes
    assert "does not provide it for this token" in notes


def test_v3_evidence_follows_statement_keys_not_wording(monkeypatch: pytest.MonkeyPatch) -> None:
    """Rewording an insight sentence must not change what it cites (no text sniffing)."""
    import app.reports.builder as builder

    def reword[T](parts: list[tuple[str, T]]) -> list[tuple[str, T]]:
        return [
            (k, s.model_copy(update={"text": f"Reworded {k} sentence."}))  # type: ignore[attr-defined]
            for k, s in parts
        ]

    base = build(evidence_bundle())
    real_wallet, real_depth = builder.wallet_parts, builder.depth_parts
    monkeypatch.setattr(builder, "wallet_parts", lambda *a: reword(real_wallet(*a)))
    monkeypatch.setattr(builder, "depth_parts", lambda *a: reword(real_depth(*a)))
    changed = build(evidence_bundle())

    def cites(p: ReportPayload) -> list[tuple[list[str], list[str]]]:
        return [
            (s.refs, s.evidence)
            for sec in p.sections
            if sec.id in ("liquidity", "wallets")
            for s in sec.statements
            if s.evidence
        ]

    assert cites(changed) == cites(base) and len(cites(base)) >= 5
    texts = all_texts(changed)
    assert "Reworded holders sentence." in texts and "Reworded route sentence." in texts


def test_v3_trade_evidence_is_labelled_as_a_sample() -> None:
    p = build(evidence_bundle())
    trades = [e for e in p.evidence if e.kind == "trade"]
    assert trades and all(e.label.startswith("Sample: one of the largest") for e in trades)


def test_report_sol_base_asset_notice_appears_once() -> None:
    """The notice sits in the liquidity section; Data notes must not repeat it."""
    p = build(sol_bundle())
    texts = [s.text for sec in p.sections for s in sec.statements]
    hits = [t for t in texts if "On-chain liquidity is not meaningful for SOL" in t]
    assert len(hits) == 1


def test_v3_every_evidence_item_is_cited_by_a_statement() -> None:
    """Only the headline-size quote is cited, so only that quote may be listed (no orphans)."""
    p = build(evidence_bundle())
    cited = {i for sec in p.sections for s in sec.statements for i in s.evidence}
    orphans = [e.id for e in p.evidence if e.kind != "source" and e.id not in cited]
    assert orphans == []
    assert [e.id for e in p.evidence if e.kind == "quote"] == ["quote:10000"]


def test_v3_a_wallet_in_several_roles_keeps_a_label_per_role() -> None:
    b = evidence_bundle()
    shared = WALLETS[0]
    w = b.wallets
    assert w is not None and w.holders is not None
    holders = w.holders.model_copy(
        update={"holders": [w.holders.holders[0].model_copy(update={"address": shared})]}
    )
    traders = [w.top_traders[0].model_copy(update={"address": shared})]
    b = b.model_copy(
        update={"wallets": w.model_copy(update={"holders": holders, "top_traders": traders})}
    )
    p = build(b)
    by_id = {e.id: e for e in p.evidence}
    ids = [i for i in by_id if shared in i]
    assert len(ids) == 3 and len(set(ids)) == 3
    labels = sorted(by_id[i].label.split(" ")[0] for i in ids)
    assert labels == ["CoinGecko", "Holder", "Sample:"]
    assert all(by_id[i].ref == shared for i in ids)
    for sec in p.sections:
        for s in sec.statements:
            for i in s.evidence:
                assert i in by_id
    cited = {i for sec in p.sections for s in sec.statements for i in s.evidence}
    assert set(ids) <= cited
