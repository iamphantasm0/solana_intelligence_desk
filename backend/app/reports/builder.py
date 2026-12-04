"""Build a report payload from a ``TokenBundle``. Pure: no I/O and no clock (``generated_at`` is
passed in), so the same bundle always gives the same payload."""

from datetime import datetime

from app.analytics.metrics import METHODOLOGY_VERSION
from app.domain.schemas import (
    BASE_ASSET_MINTS,
    BASE_ASSET_ONCHAIN_NOTICE,
    REPORT_SCHEMA_VERSION,
    DepthRow,
    ReportPayload,
    ReportSection,
    ReportSubject,
    ReportTable,
    Series,
    Statement,
    TokenBundle,
    TokenDetail,
)
from app.insights.depth import HEADLINE_USD, depth_parts, fmt_size
from app.insights.rules import dex_name
from app.insights.wallets import wallet_parts
from app.reports import evidence as ev
from app.reports import narrative as n
from app.reports.evidence import EvidenceBook

NO_MARKET_NOTICE = "Market-cap data not available from CoinGecko"
INDICATOR_KEYS = ("volume_vs_median", "dex_volume_to_liquidity", "top_pool_share", "buy_sell_ratio")
WALLET_COLUMNS = [
    "Wallet",
    "Buys",
    "Sells",
    "Buy (USD)",
    "Sell (USD)",
    "CoinGecko realised PnL (USD)",
]
POOL_COLUMNS = ["Pool", "DEX", "Reserves (USD)", "24h volume (USD)", "Buys (24h)", "Sells (24h)"]


def change_pct(series: Series | None) -> float | None:
    """Percent change from the first to the last price of a chart, or None."""
    if series is None or len(series.prices) < 2:
        return None
    first, last = series.prices[0][1], series.prices[-1][1]
    if first <= 0:
        return None
    return n.num((last / first - 1.0) * 100.0)


def _values(bundle: TokenBundle) -> dict[str, float | str | None]:
    detail = bundle.detail
    raw: dict[str, float | str | None] = {}
    if detail is not None:
        m = detail.market
        if m is not None:
            raw.update(
                price_usd=m.price_usd,
                market_cap_usd=m.market_cap_usd,
                market_cap_rank=m.market_cap_rank,
                volume_24h_usd=m.volume_24h_usd,
                change_24h_pct=m.change_24h_pct,
                change_7d_pct=m.change_7d_pct,
            )
        # Comparison values the summary (the token page's "read") refers to.
        ctx = detail.context
        raw.update(
            sol_change_24h_pct=ctx.sol_change_24h_pct,
            sol_change_7d_pct=ctx.sol_change_7d_pct,
            top_pool_volume_share=ctx.top_pool_volume_share,
            dex_volume_share=ctx.dex_volume_share,
        )
        oc = detail.onchain
        if oc is not None:
            raw.update(onchain_price_usd=oc.price_usd, onchain_volume_24h_usd=oc.volume_24h_usd)
        liq = detail.liquidity
        if liq is not None:
            raw.update(
                liquidity_total_usd=liq.total_usd,
                liquidity_pool_count=liq.pool_count,
                top_pool_share=liq.top_pool_share,
            )
            if liq.top_pool is not None:
                raw.update(
                    top_pool_name=liq.top_pool.name,
                    top_pool_dex=liq.top_pool.dex,
                    top_pool_reserve_usd=liq.top_pool.reserve_usd,
                )
    raw.update(_wallet_depth_values(bundle))
    raw["change_30d_pct"] = change_pct(bundle.chart_30d)
    for key in INDICATOR_KEYS:
        metric = bundle.indicators.get(key)
        if metric is not None:
            raw[key] = metric.value
    # Strings pass through; numbers must be finite; anything missing is left out entirely.
    return {
        k: v
        for k, v in raw.items()
        if (isinstance(v, str) and v) or (not isinstance(v, str) and n.num(v) is not None)
    }


def _wallet_depth_values(bundle: TokenBundle) -> dict[str, float | str | None]:
    raw: dict[str, float | str | None] = {}
    w = bundle.wallets
    if w is not None and w.activity is not None:
        raw.update(
            wallet_trade_count=w.activity.trade_count,
            wallet_distinct_wallets=w.activity.distinct_wallets,
            wallet_top5_buy_share=w.activity.top5_buy_share,
        )
    if w is not None and w.holders is not None:
        raw["holders_top10_pct"] = w.holders.top10_pct
    row = _headline_row(bundle)
    if row is not None:
        if row.amm.status == "ok":
            raw["depth_amm_cost_pct"] = row.amm.cost_pct
        if row.route.status in ("ok", "stale"):
            raw["depth_route_cost_pct"] = row.route.cost_pct
    return raw


def _headline_row(bundle: TokenBundle) -> DepthRow | None:
    if bundle.depth is None:
        return None
    return next((r for r in bundle.depth.rows if r.size_usd == HEADLINE_USD), None)


def _pools_table(bundle: TokenBundle) -> ReportTable | None:
    if not bundle.pools:
        return None
    rows: list[list[str | float | None]] = [
        [
            p.name or p.address,
            dex_name(p.dex) or p.dex,
            n.num(p.reserve_usd),
            n.num(p.volume_24h_usd),
            n.num(p.buys_24h),
            n.num(p.sells_24h),
        ]
        for p in bundle.pools[:10]
    ]
    return ReportTable(columns=POOL_COLUMNS, rows=rows)


def _summary(detail: TokenDetail | None, values: dict[str, float | str | None]) -> list[Statement]:
    """The token page's read, as it was when the report was built. A sentence whose numbers are
    not all in ``values`` is left out, so every ref resolves."""
    if detail is None:
        return []
    return [s for s in detail.read if all(ref in values for ref in s.refs)]


def _keep(values: dict[str, float | str | None], *refs: str) -> list[str]:
    return [r for r in refs if r in values]


def _depth_statements(
    bundle: TokenBundle, values: dict[str, float | str | None], book: EvidenceBook
) -> list[Statement]:
    """The page's depth sentences (both all-in costs, no verdict), tied to their pool and quote."""
    depth = bundle.depth
    if depth is None:
        return []
    parts = depth_parts(depth.rows, depth.pool, HEADLINE_USD)
    keys = {key for key, _ in parts}
    # Evidence is added only for what a statement cites: the headline-size quote (when the Jupiter
    # sentence is there) and the pool (when the pool sentence, or a comparing one, is there).
    quote_id: str | None = None
    if "route" in keys:
        headline = next((r for r in depth.rows if r.size_usd == HEADLINE_USD), None)
        if headline is not None:
            size = fmt_size(headline.size_usd)
            cost = n.fmt_pct(max(headline.route.cost_pct or 0.0, 0.0))
            quote_id = book.quote(
                headline.size_usd,
                f"Jupiter quote to sell {size} for USDC: all-in cost about {cost}",
                bundle.meta.mint,
                headline.route.quoted_at,
            )
    pool_id: str | None = None
    if depth.pool is not None and depth.pool.model == "constant_product" and "amm" in keys:
        label = f"Pool used for the constant-product estimate ({dex_name(depth.pool.dex) or '?'})"
        pool_id = book.pool(depth.pool.address, label, depth.as_of)
    out: list[Statement] = []
    has_amm = "depth_amm_cost_pct" in values
    for key, st in parts:
        if key == "amm":
            refs = _keep(values, "depth_amm_cost_pct")
            ids = [pool_id] if pool_id else []
        else:  # "route": Jupiter's quote, with the pool estimate when the sentence compares
            refs = _keep(values, "depth_route_cost_pct", "depth_amm_cost_pct")
            ids = ([quote_id] if quote_id else []) + ([pool_id] if pool_id and has_amm else [])
        out.append(st.model_copy(update={"refs": refs, "evidence": ids}))
    return out


def _wallet_section(
    bundle: TokenBundle, values: dict[str, float | str | None], book: EvidenceBook
) -> tuple[list[Statement], ReportTable | None]:
    w = bundle.wallets
    if w is None:
        return [], None
    activity_ids: list[str] = []
    act = w.activity
    if act is not None:
        for t in bundle.trades:
            activity_ids.append(
                book.trade(t.tx_hash, t.kind, t.volume_usd, t.wallet, t.block_time, ev.SRC_TRADES)
            )
        for f in act.wallets[:5]:
            label = (
                f"Sample: one of the largest wallets in the window, {ev.short(f.address)} "
                f"({f.buys} buys and {f.sells} sells, net {n.fmt_usd(f.net_usd)})"
            )
            activity_ids.append(book.wallet(f.address, label, act.window_end, ev.SRC_TRADES))
    holder_ids: list[str] = []
    if w.holders is not None:
        for h in w.holders.holders[:5]:
            label = f"Holder #{h.rank} {ev.short(h.address)}: {n.fmt_pct(h.percentage)} of supply"
            holder_ids.append(
                book.wallet(h.address, label, w.holders.last_updated_at, ev.SRC_HOLDERS, "holder")
            )
    out: list[Statement] = []
    for key, st in wallet_parts(w.activity, w.holders):
        if key == "holders":
            refs, ids = _keep(values, "holders_top10_pct"), holder_ids
        elif key == "net":
            refs, ids = _keep(values, "wallet_distinct_wallets", "wallet_trade_count"), activity_ids
        else:  # "buying"
            refs = _keep(values, "wallet_trade_count", "wallet_top5_buy_share")
            ids = activity_ids
        out.append(st.model_copy(update={"refs": refs, "evidence": list(ids)}))
    table = None
    traders = w.top_traders[:5]
    if traders:
        trader_ids = [
            book.wallet(
                t.address,
                f"CoinGecko top trader {ev.short(t.address)}",
                w.as_of,
                ev.SRC_TRADERS,
                "trader",
            )
            for t in traders
        ]
        out.append(
            n.fact(
                f"CoinGecko lists {len(w.top_traders)} top traders for this token. The table shows "
                f"the first {len(traders)} with CoinGecko's own all-time figures, which can be "
                "wrong for individual wallets and are not used in any statement here.",
            ).model_copy(update={"evidence": trader_ids})
        )
        table = ReportTable(
            columns=WALLET_COLUMNS,
            rows=[
                [
                    ev.short(t.address),
                    n.num(t.buys),
                    n.num(t.sells),
                    n.num(t.buy_usd),
                    n.num(t.sell_usd),
                    n.num(t.realized_pnl_usd),
                ]
                for t in traders
            ],
        )
    return out, table


def _coverage(bundle: TokenBundle, book: EvidenceBook, sources_used: set[str]) -> list[str]:
    names = ", ".join(ev.SOURCE_URLS[k][0] for k in ev.SOURCE_URLS if k in sources_used)
    out = [f"Methodology version {METHODOLOGY_VERSION}. Sources used: {names}."]
    w = bundle.wallets
    if w is not None and w.activity is not None:
        a = w.activity
        span = ""
        if a.window_start is not None and a.window_end is not None:
            span = f" ({a.window_start:%Y-%m-%d %H:%M} to {a.window_end:%Y-%m-%d %H:%M} UTC)"
        out.append(
            f"Wallet activity covers the latest {a.trade_count:,} trades CoinGecko returned"
            f"{span}, not the token's full history. Wallet behaviour tags are not part of reports."
        )
    return out


def build_token_report(bundle: TokenBundle, *, generated_at: datetime) -> ReportPayload:
    meta = bundle.meta
    values = _values(bundle)
    listed = bool(meta.coingecko_id)
    detail = bundle.detail
    market_missing = detail is None or detail.market is None
    volume_metric = bundle.indicators.get("volume_vs_median")
    volume_source = volume_metric.source if volume_metric is not None else None
    sources = dict(bundle.sources)
    if volume_source in n.SOURCE_LABELS and "volume_vs_median" in values:
        sources["volume_vs_median"] = n.SOURCE_LABELS[volume_source]

    null_indicators = {
        k: m.reason for k, m in bundle.indicators.items() if m.value is None and k in INDICATOR_KEYS
    }
    unavailable = dict(bundle.unavailable)
    if bundle.wallets is not None:
        for part, reason in bundle.wallets.unavailable.items():
            unavailable[f"wallets_{part}"] = reason
    extra: list[str] = []
    for notice in detail.notices if detail is not None else []:
        # The base-asset notice is the liquidity section's own statement below; repeating it in
        # Data notes made the SOL report say it twice.
        if notice not in (NO_MARKET_NOTICE, BASE_ASSET_ONCHAIN_NOTICE):
            extra.append(notice.rstrip(".") + ".")

    book = EvidenceBook()
    liquidity_statements = n.liquidity_statements(values)
    if meta.mint in BASE_ASSET_MINTS:
        liquidity_statements = [n.fact(BASE_ASSET_ONCHAIN_NOTICE + ".")]
    liquidity_statements += _depth_statements(bundle, values, book)
    wallet_statements, wallet_table = _wallet_section(bundle, values, book)

    sources_used: set[str] = set()
    if bundle.sources:
        for label in bundle.sources.values():
            if label == "CoinGecko":
                sources_used.add("coingecko")
            elif label.startswith("GeckoTerminal"):
                sources_used.add("geckoterminal")
    if bundle.wallets is not None and (bundle.wallets.activity or bundle.wallets.top_traders):
        sources_used.add("geckoterminal")
    if bundle.depth is not None and any(
        r.route.status in ("ok", "stale") for r in bundle.depth.rows
    ):
        sources_used.add("jupiter")
    for key in ev.SOURCE_URLS:
        if key in sources_used:
            book.source(key)

    sections: list[ReportSection] = []
    summary = _summary(detail, values)
    if summary:
        sections.append(ReportSection(id="summary", heading="Summary", statements=summary))
    sections += [
        ReportSection(
            id="market",
            heading="Market snapshot",
            statements=n.market_statements(values, listed=listed, market_missing=market_missing),
        ),
        ReportSection(
            id="liquidity",
            heading="Liquidity and pools",
            statements=liquidity_statements,
            table=_pools_table(bundle),
        ),
    ]
    if wallet_statements:
        sections.append(
            ReportSection(
                id="wallets",
                heading="Wallets",
                statements=wallet_statements,
                table=wallet_table,
            )
        )
    sections += [
        ReportSection(
            id="performance",
            heading="Price performance",
            statements=n.performance_statements(values),
        ),
        ReportSection(
            id="activity",
            heading="Activity",
            statements=n.activity_statements(values, volume_source),
        ),
    ]
    evidence = book.items()
    if evidence:
        # Rendered from ``ReportPayload.evidence``; the section itself holds no sentences.
        sections.append(ReportSection(id="evidence", heading="Evidence", statements=[]))
    sections.append(
        ReportSection(
            id="notes",
            heading="Data notes",
            statements=n.notes_statements(
                unavailable, null_indicators, extra, _coverage(bundle, book, sources_used)
            ),
        )
    )
    as_of = bundle.components_as_of
    return ReportPayload(
        schema_version=REPORT_SCHEMA_VERSION,
        title=f"{meta.name} ({meta.symbol}) research report",
        subject=ReportSubject(
            mint=meta.mint,
            symbol=meta.symbol,
            name=meta.name,
            coingecko_id=meta.coingecko_id,
            image_url=meta.image_url,
        ),
        generated_at=generated_at,
        data_as_of=min(as_of.values()) if as_of else generated_at,
        components_as_of=dict(as_of),
        methodology_version=METHODOLOGY_VERSION,
        sources=sources,
        values=values,
        sections=sections,
        evidence=evidence,
    )
