"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { CoinGeckoAttribution } from "@/components/attribution/CoinGeckoAttribution";
import { ChangePill } from "@/components/data/ChangePill";
import { DataTable, type Column } from "@/components/data/DataTable";
import { TokenIcon } from "@/components/data/TokenIcon";
import { cardClass } from "@/components/ui/Card";
import { buttonClass } from "@/components/ui/Message";
import { apiClient, apiSend } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import type { Page, ReportSummary, TokenRow } from "@/lib/api/types";
import { formatUsd } from "@/lib/format";
import { formatUtc } from "@/lib/report-format";
import { RecentChanges } from "./RecentChanges";
import { useWallets } from "./WalletProviders";
import { useSession, useSignIn } from "./useSignIn";

type Watchlist = components["schemas"]["WatchlistRows"];

function SignedOut() {
  const wallets = useWallets();
  const { signIn, pending, error } = useSignIn();
  return (
    <section className={`${cardClass} max-w-xl space-y-3 p-6`} aria-labelledby="wl-signed-out">
      <h2 id="wl-signed-out" className="font-serif text-[26px] leading-tight">
        Connect a wallet to see your watchlist
      </h2>
      <p className="text-[15px] text-muted">
        Signing in proves you own the wallet address. It sends no transaction and costs no fees.
      </p>
      {wallets.length === 0 ? (
        <p className="text-[13px] text-muted">
          No Solana wallet found. Install Phantom, Solflare or Backpack, then reload this page.
        </p>
      ) : (
        <div className="flex flex-wrap gap-2">
          {wallets.map((w) => (
            <button
              key={w.name}
              type="button"
              disabled={pending}
              onClick={() => signIn(w)}
              className={buttonClass("primary")}
            >
              {wallets.length === 1 ? "Connect wallet" : `Connect ${w.name}`}
            </button>
          ))}
        </div>
      )}
      {error && (
        <p role="alert" className="text-[13px] text-fg">
          {error}
        </p>
      )}
    </section>
  );
}

function WatchedTokens() {
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ["watchlist", "rows"],
    queryFn: () => apiClient<Watchlist>("/api/v1/watchlist"),
  });
  const remove = useMutation({
    mutationFn: (mint: string) => apiSend("DELETE", `/api/v1/watchlist/${mint}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["watchlist"] }),
  });

  const columns: Column<TokenRow>[] = [
    {
      key: "token",
      header: "Token",
      cell: (t) => (
        <Link href={`/token/${t.mint}`} className="flex items-center gap-2.5 hover:underline">
          <TokenIcon src={t.image_url ?? t.market?.image_url} symbol={t.symbol} />
          <span className="min-w-0">
            <span className="block font-semibold">{t.symbol}</span>
            <span className="block max-w-[11rem] truncate text-[12.5px] text-muted">{t.name}</span>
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
    { key: "change_24h", header: "24h", numeric: true, cell: (t) => <ChangePill value={t.market?.change_24h_pct} digits={1} /> },
    { key: "market_cap", header: "Market cap", numeric: true, cell: (t) => formatUsd(t.market?.market_cap_usd) },
    { key: "volume", header: "24h volume", numeric: true, cell: (t) => formatUsd(t.market?.volume_24h_usd) },
    {
      key: "remove",
      header: <span className="sr-only">Remove</span>,
      numeric: true,
      cell: (t) => (
        <button
          type="button"
          onClick={() => remove.mutate(t.mint)}
          disabled={remove.isPending}
          aria-label={`Remove ${t.symbol} from watchlist`}
          className="text-[13px] text-muted hover:text-fg"
        >
          Remove
        </button>
      ),
    },
  ];

  if (q.isPending) return <p className="text-muted">Loading your watchlist…</p>;
  if (q.isError) return <p role="alert">Couldn&apos;t load your watchlist. Reload to try again.</p>;
  return (
    <DataTable
      caption="Watched tokens"
      columns={columns}
      rows={q.data.items}
      rowKey={(t) => t.mint}
      className={`${cardClass} py-1`}
      empty={
        <>
          Nothing watched yet. Open a token and choose the star, or{" "}
          <Link href="/discover" className="underline">
            browse tokens
          </Link>
          .
        </>
      }
    />
  );
}

function MyResearch() {
  const q = useQuery({
    queryKey: ["watchlist", "research"],
    queryFn: () => apiClient<Page<ReportSummary>>("/api/v1/reports?mine=1&per_page=50"),
  });
  const columns: Column<ReportSummary>[] = [
    {
      key: "title",
      header: "Report",
      cell: (r) => (
        <Link href={`/reports/${r.slug}`} className="flex items-center gap-2.5 hover:underline">
          <TokenIcon src={r.subject.image_url} symbol={r.subject.symbol} />
          <span className="min-w-0">
            <span className="block font-medium">{r.title}</span>
            <span className="block text-xs text-muted">{r.subject.symbol}</span>
          </span>
        </Link>
      ),
    },
    { key: "generated", header: "Generated", numeric: true, cell: (r) => formatUtc(r.generated_at) },
  ];
  if (q.isPending) return <p className="text-muted">Loading your research…</p>;
  if (q.isError) return <p role="alert">Couldn&apos;t load your research.</p>;
  return (
    <DataTable
      caption="My research reports, newest first"
      columns={columns}
      rows={q.data.items}
      rowKey={(r) => r.slug}
      className={`${cardClass} py-1`}
      empty="No reports yet. Reports you generate while signed in are listed here."
    />
  );
}

/** The signed-in user's watched tokens and "My research"; a connect prompt when signed out. */
export function WatchlistView() {
  const session = useSession();
  if (session.isPending) return <p className="text-muted">Loading…</p>;
  if (!session.data) return <SignedOut />;
  return (
    <div className="space-y-10">
      <section aria-labelledby="wl-tokens" className="space-y-3">
        <h2 id="wl-tokens" className="font-serif text-[28px] leading-tight">
          Watched tokens
        </h2>
        <WatchedTokens />
        <CoinGeckoAttribution variant="inline" />
      </section>
      <section aria-labelledby="wl-changes" className="space-y-3">
        <h2 id="wl-changes" className="font-serif text-[28px] leading-tight">
          Recent changes
        </h2>
        <RecentChanges />
      </section>
      <section aria-labelledby="wl-research" className="space-y-3">
        <h2 id="wl-research" className="font-serif text-[28px] leading-tight">
          My research
        </h2>
        <MyResearch />
      </section>
    </div>
  );
}
