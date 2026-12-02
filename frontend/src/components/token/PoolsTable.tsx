import Link from "next/link";
import { DataTable, type Column } from "@/components/data/DataTable";
import { MetricValue } from "@/components/data/MetricValue";
import { Panel } from "@/components/overview/Panel";
import type { PoolRow } from "@/lib/api/types";
import { formatCompact, formatRelativeTime, formatUsd } from "@/lib/format";

const columns: Column<PoolRow>[] = [
  {
    key: "name",
    header: "Pool",
    cell: (p) => (
      <Link href={`/pool/${p.address}`} className="font-medium whitespace-nowrap text-accent hover:underline">
        {p.name ?? "Unnamed pool"}
      </Link>
    ),
  },
  { key: "dex", header: "DEX", cell: (p) => <span className="whitespace-nowrap">{p.dex ?? "—"}</span> },
  { key: "price", header: "Price", numeric: true, cell: (p) => <MetricValue value={p.price_usd} format={formatUsd} /> },
  {
    key: "reserve",
    header: "Reserve",
    numeric: true,
    cell: (p) => <MetricValue value={p.reserve_usd} format={formatUsd} />,
  },
  {
    key: "vol",
    header: "24h volume",
    numeric: true,
    cell: (p) => <MetricValue value={p.volume_24h_usd} format={formatUsd} />,
  },
  {
    key: "trades",
    header: "24h buys / sells",
    numeric: true,
    cell: (p) =>
      p.buys_24h == null && p.sells_24h == null ? "—" : `${formatCompact(p.buys_24h)} / ${formatCompact(p.sells_24h)}`,
  },
  { key: "age", header: "Age", numeric: true, cell: (p) => (p.created_at ? formatRelativeTime(p.created_at) : "—") },
];

export function PoolsTable({ pools, isBaseAsset = false }: { pools: PoolRow[]; isBaseAsset?: boolean }) {
  return (
    <Panel title="Pools" className="overflow-hidden">
      <div className="-m-4">
        <DataTable
          caption="Liquidity pools"
          columns={columns}
          rows={pools}
          rowKey={(p) => p.address}
          empty={
            isBaseAsset
              ? "Pools are hidden for SOL, the base asset of most pools: its pool list is dominated by unrelated pairs."
              : "No pools found for this token"
          }
        />
      </div>
    </Panel>
  );
}
