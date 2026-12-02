import { formatNumber } from "@/lib/format";

/** 24h buys vs sells as one proportional bar, with the counts written out. */
export function BuySellBar({ buys, sells }: { buys: number | null | undefined; sells: number | null | undefined }) {
  if (buys == null || sells == null || buys + sells === 0) {
    return <p className="text-muted">No trades reported in the last 24 hours</p>;
  }
  const total = buys + sells;
  const buyPct = (buys / total) * 100;
  return (
    <div>
      <div
        role="img"
        aria-label={`${formatNumber(buys, { maximumFractionDigits: 0 })} buys and ${formatNumber(sells, { maximumFractionDigits: 0 })} sells in 24 hours`}
        className="flex h-3 gap-0.5 overflow-hidden"
      >
        <div className="rounded-l-sm bg-pos" style={{ width: `${buyPct}%` }} />
        <div className="rounded-r-sm bg-neg" style={{ width: `${100 - buyPct}%` }} />
      </div>
      <div className="mt-1.5 flex justify-between text-[13px]">
        <span>
          <span className="text-pos">Buys</span> {formatNumber(buys, { maximumFractionDigits: 0 })} ({buyPct.toFixed(0)}%)
        </span>
        <span>
          <span className="text-neg">Sells</span> {formatNumber(sells, { maximumFractionDigits: 0 })} ({(100 - buyPct).toFixed(0)}%)
        </span>
      </div>
    </div>
  );
}
