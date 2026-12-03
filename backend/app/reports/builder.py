"""Build a report payload from a ``TokenBundle``. Pure: no I/O and no clock (``generated_at`` is
passed in), so the same bundle always gives the same payload."""

from datetime import datetime

from app.analytics.metrics import METHODOLOGY_VERSION
from app.domain.schemas import (
    BASE_ASSET_MINTS,
    BASE_ASSET_ONCHAIN_NOTICE,
    REPORT_SCHEMA_VERSION,
    ReportPayload,
    ReportSection,
    ReportSubject,
    ReportTable,
    Series,
    Statement,
    TokenBundle,
    TokenDetail,
)
from app.insights.rules import dex_name
from app.reports import narrative as n

NO_MARKET_NOTICE = "Market-cap data not available from CoinGecko"
INDICATOR_KEYS = ("volume_vs_median", "dex_volume_to_liquidity", "top_pool_share", "buy_sell_ratio")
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
    extra: list[str] = []
    for notice in detail.notices if detail is not None else []:
        if notice != NO_MARKET_NOTICE:
            extra.append(notice.rstrip(".") + ".")
    if meta.mint in BASE_ASSET_MINTS and BASE_ASSET_ONCHAIN_NOTICE + "." not in extra:
        extra.append(BASE_ASSET_ONCHAIN_NOTICE + ".")

    liquidity_statements = n.liquidity_statements(values)
    if meta.mint in BASE_ASSET_MINTS:
        liquidity_statements = [n.fact(BASE_ASSET_ONCHAIN_NOTICE + ".")]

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
            id="performance",
            heading="Price performance",
            statements=n.performance_statements(values),
        ),
        ReportSection(
            id="liquidity",
            heading="Liquidity and pools",
            statements=liquidity_statements,
            table=_pools_table(bundle),
        ),
        ReportSection(
            id="activity",
            heading="Activity",
            statements=n.activity_statements(values, volume_source),
        ),
        ReportSection(
            id="notes",
            heading="Data notes",
            statements=n.notes_statements(bundle.unavailable, null_indicators, extra),
        ),
    ]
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
    )
