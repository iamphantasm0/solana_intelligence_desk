"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { CoinGeckoAttribution } from "@/components/attribution/CoinGeckoAttribution";
import { AsOfBadge } from "@/components/data/AsOfBadge";
import { type Column, DataTable } from "@/components/data/DataTable";
import { MetricValue } from "@/components/data/MetricValue";
import { Statement } from "@/components/reports/Statement";
import { BigFigure } from "@/components/ui/BigFigure";
import { Card, CardSkeleton } from "@/components/ui/Card";
import { apiClient } from "@/lib/api/client";
import type { TokenWallets, TraderRow } from "@/lib/api/types";
import { DASH, formatNumber, formatPct, formatShare, formatUsdCompact, shortAddress } from "@/lib/format";

const TITLE = "Who is trading this?";
const count = (n: number | null | undefined) => formatNumber(n, { maximumFractionDigits: 0 });

/** Count and dollars in one cell: "12 · $4.2K". A wallet with no count shows only dollars. */
function flow(n: number | null | undefined, usd: number | null | undefined) {
  if (n == null && usd == null) return DASH;
  return `${count(n)} · ${formatUsdCompact(usd)}`;
}

const columns: Column<TraderRow>[] = [
  {
    key: "wallet",
    header: "Wallet",
    cell: (t) => (
      <span className="inline-flex flex-wrap items-center gap-x-2 gap-y-1">
        <Link href={`/wallet/${t.address}`} prefetch={false} className="num font-medium hover:underline" title={t.address}>
          {shortAddress(t.address)}
        </Link>
        <a
          href={t.explorer_url}
          target="_blank"
          rel="noopener noreferrer"
          className="link-u text-xs text-muted"
          aria-label={`${shortAddress(t.address)} on Solscan`}
        >
          Solscan
        </a>
        {t.label && (
          <span
            title="A label supplied by CoinGecko"
            className="inline-flex h-5 items-center rounded-full border border-line px-2 text-[11.5px] leading-none text-muted"
          >
            CoinGecko label: {t.label}
          </span>
        )}
      </span>
    ),
  },
  { key: "buys", header: "Buys (count · USD)", numeric: true, cell: (t) => flow(t.buys, t.buy_usd) },
  { key: "sells", header: "Sells (count · USD)", numeric: true, cell: (t) => flow(t.sells, t.sell_usd) },
  {
    key: "realized",
    header: "Realized PnL (CoinGecko)",
    numeric: true,
    cell: (t) => <MetricValue value={t.realized_pnl_usd} format={formatUsdCompact} />,
  },
  {
    key: "unrealized",
    header: "Unrealized PnL (CoinGecko)",
    numeric: true,
    cell: (t) => <MetricValue value={t.unrealized_pnl_usd} format={formatUsdCompact} />,
  },
];

/** The section for a response already in hand (the container below fetches it). */
export function WalletActivityView({ data }: { data: TokenWallets }) {
  const { activity, holders, top_traders: traders, read, unavailable } = data;
  const hasActivity = !!activity && activity.trade_count > 0;
  const hasHolders = holders?.top10_pct != null;
  const unsupported = unavailable.top_traders === "not_supported_for_token";
  const nothing = !hasActivity && !hasHolders && traders.length === 0;
  const missing = Object.entries(unavailable).filter(([part]) => !(part === "top_traders" && unsupported));

  return (
    <Card
      title={TITLE}
      aside={<AsOfBadge asOf={data.as_of} stale={data.stale} />}
      footer={<CoinGeckoAttribution variant="inline" onchain />}
    >
      {data.stale && (
        <p role="status" className="mb-3 text-[13px] text-muted">
          CoinGecko is slow to respond, so this section shows the last data it returned.
        </p>
      )}
      {nothing ? (
        <p role="status" className="text-sm text-muted">
          {missing.length > 0
            ? "Wallet data is temporarily unavailable for this token."
            : "No wallet activity found for this token yet."}
        </p>
      ) : (
        <>
          {read.length > 0 && (
            <ul className="mb-4 grid gap-x-8 gap-y-3 md:grid-cols-2">
              {read.map((s, i) => (
                <Statement key={i} statement={s} />
              ))}
            </ul>
          )}
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {hasActivity && (
              <>
                <BigFigure
                  label="Wallets trading"
                  value={count(activity.distinct_wallets)}
                  sub={`in the latest ${count(activity.trade_count)} trades`}
                />
                <BigFigure
                  label="Net buyers vs sellers"
                  value={`${count(activity.net_buyer_wallets)} vs ${count(activity.net_seller_wallets)}`}
                  sub="wallets that bought more vs sold more"
                />
                <BigFigure
                  label="Top 5 buyers' share"
                  value={formatShare(activity.top5_buy_share)}
                  sub="of buying in those trades"
                />
              </>
            )}
            {hasHolders && (
              <BigFigure
                label="Top 10 holders"
                value={formatPct(holders?.top10_pct, { digits: 1 })}
                sub="of supply (pools and exchanges can be among them)"
              />
            )}
          </div>
        </>
      )}
      {unsupported && (
        <p role="status" className="mt-4 text-[13px] text-muted">
          CoinGecko does not provide top traders for this token (it skips SOL, stablecoins and tokens created before
          September 2023).
        </p>
      )}
      {missing.length > 0 && !nothing && (
        <p role="status" className="mt-4 text-[13px] text-muted">
          Temporarily unavailable from CoinGecko:{" "}
          {missing.map(([part]) => part.replaceAll("_", " ")).join(", ")}.
        </p>
      )}
      {traders.length > 0 && (
        <div className="mt-5">
          <h3 className="text-[13.5px] font-semibold">CoinGecko&apos;s top traders</h3>
          <DataTable
            className="mt-2"
            caption="Top traders of this token, from CoinGecko"
            columns={columns}
            rows={traders}
            rowKey={(t) => t.address}
          />
          <p className="mt-2 text-xs text-muted">
            Trader counts, dollars and PnL are CoinGecko&apos;s all-time figures for each wallet. PnL can be wrong for
            individual wallets, so treat it as CoinGecko&apos;s number only.
          </p>
        </div>
      )}
    </Card>
  );
}

export function WalletActivity({ mint }: { mint: string }) {
  const { data, isPending, isError } = useQuery({
    queryKey: ["token-wallets", mint],
    queryFn: ({ signal }) => apiClient<TokenWallets>(`/api/v1/tokens/${mint}/wallets`, { signal }),
    staleTime: 60_000,
  });
  if (isPending) return <CardSkeleton title={TITLE} rows={4} />;
  if (isError || !data) {
    return (
      <Card title={TITLE} footer={<CoinGeckoAttribution variant="inline" onchain />}>
        <p role="status" className="text-sm text-muted">
          Wallet data is temporarily unavailable.
        </p>
      </Card>
    );
  }
  return <WalletActivityView data={data} />;
}
