import type { Metadata } from "next";
import Link from "next/link";
import { AsOfBadge } from "@/components/data/AsOfBadge";
import { ChangePill } from "@/components/data/ChangePill";
import { DataTable, type Column } from "@/components/data/DataTable";
import { MetricValue } from "@/components/data/MetricValue";
import { TokenIcon } from "@/components/data/TokenIcon";
import { Unavailable } from "@/components/data/Unavailable";
import { CoinGeckoAttribution } from "@/components/attribution/CoinGeckoAttribution";
import { apiServer } from "@/lib/api/server";
import type { Page, TokenRow } from "@/lib/api/types";
import { apiQuery, discoverHref, parseDiscoverParams, type DiscoverSort } from "@/lib/discover-params";
import { formatRatio, formatUsd, formatVsMedian } from "@/lib/format";

export const metadata: Metadata = { title: "Discover Solana tokens" };

const nav = "rounded-sm border border-line px-3 py-1.5 text-[13px] hover:bg-hover";
const navOff = "rounded-sm border border-line px-3 py-1.5 text-[13px] text-faint";

export default async function DiscoverPage({ searchParams }: PageProps<"/discover">) {
  const params = parseDiscoverParams(await searchParams);
  const res = await apiServer<Page<TokenRow>>(`/api/v1/tokens?${apiQuery(params)}`);

  const sortHref = (key: string) =>
    discoverHref({
      ...params,
      sort: key as DiscoverSort,
      order: params.sort === key && params.order === "desc" ? "asc" : "desc",
      page: 1,
    });

  const columns: Column<TokenRow>[] = [
    {
      key: "rank",
      header: "#",
      numeric: true,
      className: "w-10",
      cell: (t) => t.market?.market_cap_rank ?? "—",
    },
    {
      key: "token",
      header: "Token",
      cell: (t) => (
        <Link href={`/token/${t.mint}`} className="flex items-center gap-2.5 hover:underline">
          <TokenIcon src={t.image_url ?? t.market?.image_url} symbol={t.symbol} />
          <span className="min-w-0">
            <span className="block font-medium">{t.symbol}</span>
            <span className="block max-w-[11rem] truncate text-xs text-muted">{t.name}</span>
          </span>
        </Link>
      ),
    },
    {
      key: "price",
      header: "Price",
      numeric: true,
      cell: (t) => formatUsd(t.market?.price_usd ?? t.onchain?.price_usd),
    },
    {
      key: "change_24h",
      header: "24h",
      numeric: true,
      sortKey: "change_24h",
      cell: (t) => <ChangePill value={t.market?.change_24h_pct} />,
    },
    { key: "change_7d", header: "7d", numeric: true, cell: (t) => <ChangePill value={t.market?.change_7d_pct} /> },
    {
      key: "market_cap",
      header: "Market cap",
      numeric: true,
      sortKey: "market_cap",
      cell: (t) => formatUsd(t.market?.market_cap_usd),
    },
    {
      key: "volume_24h",
      header: "24h volume",
      numeric: true,
      sortKey: "volume_24h",
      cell: (t) => formatUsd(t.market?.volume_24h_usd),
    },
    {
      key: "liquidity",
      header: "On-chain liquidity",
      numeric: true,
      cell: (t) => <MetricValue value={t.onchain?.liquidity_usd} format={formatUsd} reason="data_unavailable" />,
    },
    {
      key: "volume_vs_median",
      header: "Volume vs median",
      numeric: true,
      sortKey: "volume_vs_median",
      cell: (t) => (
        <MetricValue
          value={t.indicators?.volume_vs_median?.value}
          format={formatVsMedian}
          reason={t.indicators?.volume_vs_median?.reason ?? "data_unavailable"}
        />
      ),
    },
    {
      key: "dex_vol_liq",
      header: "DEX vol / liquidity",
      numeric: true,
      sortKey: "dex_vol_liq",
      cell: (t) => (
        <MetricValue
          value={t.indicators?.dex_volume_to_liquidity?.value}
          format={formatRatio}
          reason={t.indicators?.dex_volume_to_liquidity?.reason ?? "data_unavailable"}
        />
      ),
    },
    {
      key: "link",
      header: <span className="sr-only">Details</span>,
      className: "w-16",
      cell: (t) => (
        <Link href={`/token/${t.mint}`} className="text-accent hover:underline">
          View<span className="sr-only"> {t.symbol}</span>
        </Link>
      ),
    },
  ];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
        <div>
          <h1 className="text-3xl leading-tight">Discover Solana tokens</h1>
          <p className="max-w-[68ch] text-muted">
            Browse tracked tokens and sort by market cap, volume, 24h change, volume against the 7-day median or DEX volume to liquidity. Looking for a
            specific token or pool? Search lives in the header.
          </p>
        </div>
        {res.ok && <AsOfBadge asOf={res.data.as_of} stale={res.data.stale} />}
      </div>

      {!res.ok ? (
        <Unavailable reason="data_unavailable" />
      ) : (
        (() => {
          const { items, total, per_page, page } = res.data;
          const pages = Math.max(1, Math.ceil(total / per_page));
          const prev = page > 1 ? discoverHref({ ...params, page: page - 1 }) : null;
          const next = page < pages ? discoverHref({ ...params, page: page + 1 }) : null;
          return (
            <section className="rounded-sm border border-line bg-raised">
              <DataTable
                caption="Solana tokens"
                columns={columns}
                rows={items}
                rowKey={(t) => t.mint}
                sort={{ key: params.sort, dir: params.order }}
                sortHref={sortHref}
                empty={
                  page > pages ? (
                    <>
                      That page is past the end.{" "}
                      <Link href={discoverHref({ ...params, page: 1 })} className="text-accent underline">
                        Back to page 1
                      </Link>
                    </>
                  ) : (
                    "No tokens tracked yet"
                  )
                }
              />
              <nav
                aria-label="Pagination"
                className="flex items-center justify-between gap-3 border-t border-line px-3 py-2.5"
              >
                {prev ? (
                  <Link href={prev} className={nav} rel="prev">
                    ← Previous
                  </Link>
                ) : (
                  <span className={navOff}>← Previous</span>
                )}
                <span className="text-[13px] text-muted">
                  Page {page} of {pages}
                </span>
                {next ? (
                  <Link href={next} className={nav} rel="next">
                    Next →
                  </Link>
                ) : (
                  <span className={navOff}>Next →</span>
                )}
              </nav>
            </section>
          );
        })()
      )}
      <CoinGeckoAttribution variant="inline" onchain />
    </div>
  );
}
