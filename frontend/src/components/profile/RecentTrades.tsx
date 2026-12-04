import Link from "next/link";
import { type Column, DataTable } from "@/components/data/DataTable";
import { Card } from "@/components/ui/Card";
import type { WalletTrade } from "@/lib/api/types";
import { formatRelativeTime, formatUsd, shortAddress } from "@/lib/format";

const columns: Column<WalletTrade>[] = [
  {
    key: "time",
    header: "When",
    cell: (t) => <time dateTime={t.block_time}>{formatRelativeTime(t.block_time)}</time>,
  },
  { key: "side", header: "Side", cell: (t) => (t.kind === "buy" ? "Buy" : "Sell") },
  {
    key: "token",
    header: "Token",
    cell: (t) => (
      <Link href={`/token/${t.mint}`} className="font-medium hover:underline" title={t.mint}>
        {t.symbol ?? shortAddress(t.mint)}
      </Link>
    ),
  },
  { key: "usd", header: "Value", numeric: true, cell: (t) => formatUsd(t.volume_usd) },
  {
    key: "tx",
    header: "Transaction",
    cell: (t) => (
      <a href={t.explorer_url} target="_blank" rel="noopener noreferrer" className="link-u num text-xs">
        {shortAddress(t.tx_hash, 4, 4)}
      </a>
    ),
  },
];

/** The wallet's newest trades (at most 25), each linking to its transaction. */
export function RecentTrades({ trades }: { trades: WalletTrade[] }) {
  return (
    <Card title="Recent trades" source="Newest first" flush>
      <DataTable
        caption="Recent trades by this wallet"
        columns={columns}
        rows={trades}
        rowKey={(t) => t.tx_hash + t.mint + t.kind + t.block_time}
        empty="No trades in the last 7 days."
      />
    </Card>
  );
}
