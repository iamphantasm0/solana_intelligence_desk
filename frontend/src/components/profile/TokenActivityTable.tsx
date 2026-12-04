import Link from "next/link";
import { type Column, DataTable } from "@/components/data/DataTable";
import { MetricValue } from "@/components/data/MetricValue";
import { Card } from "@/components/ui/Card";
import type { WalletPnl, WalletTokenFlow } from "@/lib/api/types";
import { formatUsdCompact, shortAddress } from "@/lib/format";

/** The wallet's most-traded tokens in the window, with CoinGecko's all-time realized PnL beside each. */
export function TokenActivityTable({ rows, pnl }: { rows: WalletTokenFlow[]; pnl: WalletPnl | null | undefined }) {
  const byMint = new Map((pnl?.tokens ?? []).map((t) => [t.mint, t]));
  const columns: Column<WalletTokenFlow>[] = [
    {
      key: "token",
      header: "Token",
      cell: (r) => (
        <Link href={`/token/${r.mint}`} className="font-medium hover:underline" title={r.mint}>
          {r.symbol ?? shortAddress(r.mint)}
        </Link>
      ),
    },
    { key: "trades", header: "Trades", numeric: true, cell: (r) => r.trades },
    { key: "bought", header: "Bought", numeric: true, cell: (r) => formatUsdCompact(r.buy_usd) },
    { key: "sold", header: "Sold", numeric: true, cell: (r) => formatUsdCompact(r.sell_usd) },
    { key: "net", header: "Net", numeric: true, cell: (r) => formatUsdCompact(r.net_usd) },
  ];
  if (pnl) {
    columns.push({
      key: "realized",
      header: "Realized PnL (CoinGecko)",
      numeric: true,
      cell: (r) => <MetricValue value={byMint.get(r.mint)?.realized_pnl_usd} format={formatUsdCompact} />,
    });
  }
  return (
    <Card title="Tokens traded" source="Last 7 days" flush>
      <DataTable
        caption="Tokens this wallet traded in the last 7 days"
        columns={columns}
        rows={rows}
        rowKey={(r) => r.mint}
        empty="No tokens traded in the window."
      />
      <p className="px-[18px] pt-1 pb-4 text-xs text-muted">
        Bought, sold and net are the 7-day trades CoinGecko returned, in USD at trade time. Realized PnL is CoinGecko&apos;s own
        all-time figure for the token; SID does not compute it, and it can be wrong for individual wallets.
      </p>
    </Card>
  );
}
