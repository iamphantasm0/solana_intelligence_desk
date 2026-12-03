"use client";

import { Suspense } from "react";
import { Card } from "@/components/ui/Card";
import { rangeToDays } from "@/lib/chart-range";
import { RangeTabs, useRange } from "./RangeTabs";
import { SeriesChart } from "./SeriesChart";

function Chart({ mint }: { mint: string }) {
  const [range] = useRange();
  const days = rangeToDays(range);
  return (
    <SeriesChart key={days} path={`/api/v1/tokens/${mint}/chart?days=${days}`} label={`${range}`} intraday={days <= 7} />
  );
}

/** Full-width price and volume card with range tabs. */
export function PriceChart({ mint }: { mint: string }) {
  return (
    <Card
      id="chart"
      title="Price and volume"
      className="mt-3"
      bodyClassName="!pb-2.5"
      aside={
        <Suspense fallback={null}>
          <RangeTabs />
        </Suspense>
      }
    >
      <Suspense fallback={<div className="h-[300px] animate-pulse rounded-lg bg-raised motion-reduce:animate-none sm:h-[380px]" />}>
        <Chart mint={mint} />
      </Suspense>
    </Card>
  );
}
