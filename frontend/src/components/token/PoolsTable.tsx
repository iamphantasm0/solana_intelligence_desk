import Link from "next/link";
import { CoinGeckoAttribution } from "@/components/attribution/CoinGeckoAttribution";
import { DataTable, type Column } from "@/components/data/DataTable";
import { MetricValue } from "@/components/data/MetricValue";
import { Card } from "@/components/ui/Card";
import type { PoolRow } from "@/lib/api/types";
import { DASH, formatDex, formatNumber, formatUsd, formatUsdCompact } from "@/lib/format";

const opened = (iso: string | null | undefined) => {
  if (!iso) return DASH;
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? DASH : d.toLocaleDateString("en-US", { month: "short", year: "numeric", timeZone: "UTC" });
};
const count = (n: number | null | undefined) => formatNumber(n, { maximumFractionDigits: 0 });

const columns: Column<PoolRow>[] = [
  {
    key: "name",
    header: "Pool",
    cell: (p) => (
      <>
        <Link href={`/pool/${p.address}`} prefetch={false} className="font-medium hover:underline">
          {p.name ?? "Unnamed pool"}
        </Link>
        {p.dex && <span className="ml-1.5 text-muted">{formatDex(p.dex)}</span>}
      </>
    ),
  },
  { key: "reserve", header: "Liquidity", numeric: true, cell: (p) => <MetricValue value={p.reserve_usd} format={formatUsdCompact} /> },
  { key: "vol", header: "24h volume", numeric: true, cell: (p) => <MetricValue value={p.volume_24h_usd} format={formatUsdCompact} /> },
  { key: "price", header: "Price", numeric: true, cell: (p) => <MetricValue value={p.price_usd} format={formatUsd} /> },
  { key: "buys", header: "Buys", numeric: true, cell: (p) => count(p.buys_24h) },
  { key: "sells", header: "Sells", numeric: true, cell: (p) => count(p.sells_24h) },
  { key: "opened", header: "Opened", numeric: true, cell: (p) => opened(p.created_at) },
];

export function PoolsTable({ pools, isBaseAsset = false }: { pools: PoolRow[]; isBaseAsset?: boolean }) {
  return (
    <Card title="Pools by liquidity" flush className="overflow-hidden" footer={<CoinGeckoAttribution variant="inline" onchain />}>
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
    </Card>
  );
}
