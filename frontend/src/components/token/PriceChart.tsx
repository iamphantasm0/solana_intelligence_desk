"use client";

import { Suspense } from "react";
import { Panel } from "@/components/overview/Panel";
import { rangeToDays } from "@/lib/chart-range";
import { RangeTabs, useRange } from "./RangeTabs";
import { SeriesChart } from "./SeriesChart";

function Chart({ mint }: { mint: string }) {
  const [range] = useRange();
  const days = rangeToDays(range);
  return (
    <SeriesChart
      key={days}
      path={`/api/v1/tokens/${mint}/chart?days=${days}`}
      label={`${range}`}
      intraday={days <= 7}
    />
  );
}

export function PriceChart({ mint }: { mint: string }) {
  return (
    <Panel
      title="Price and volume"
      aside={
        <Suspense fallback={null}>
          <RangeTabs />
        </Suspense>
      }
    >
      <Suspense fallback={<div className="h-[320px] animate-pulse rounded-sm bg-hover" />}>
        <Chart mint={mint} />
      </Suspense>
    </Panel>
  );
}
