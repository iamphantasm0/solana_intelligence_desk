import { SegBar, SegLegend } from "@/components/ui/viz";
import { formatNumber } from "@/lib/format";

/** 24h buys vs sells as one proportional bar, with the counts written out. */
export function BuySellBar({ buys, sells }: { buys: number | null | undefined; sells: number | null | undefined }) {
  if (buys == null || sells == null || buys + sells === 0) {
    return <p className="text-muted">No trades reported in the last 24 hours</p>;
  }
  const total = buys + sells;
  const buyPct = (buys / total) * 100;
  const n = (v: number) => formatNumber(v, { maximumFractionDigits: 0 });
  return (
    <div>
      <SegBar
        height={10}
        label={`${n(buys)} buys and ${n(sells)} sells in 24 hours`}
        parts={[
          { value: buys, tone: "up", label: "Buys" },
          { value: sells, tone: "down", label: "Sells" },
        ]}
      />
      <SegLegend
        left={
          <>
            <b className="num">{n(buys)}</b> buys ({buyPct.toFixed(0)}%)
          </>
        }
        right={
          <>
            <b className="num">{n(sells)}</b> sells ({(100 - buyPct).toFixed(0)}%)
          </>
        }
      />
    </div>
  );
}
