"use client";

import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { useHydrated } from "@/lib/use-hydrated";
import type { Series } from "@/lib/api/types";
import { MiniBars, SegLegend, type Tone } from "@/components/ui/viz";
import { formatUsd } from "@/lib/format";
import { dailyVolumes, sparkPath } from "./TokenSparkline";

/** Past days' volume (neutral) and the last 24h (series colour), with the median as a rule. */
export function VolumeDays({ mint, now, median }: { mint: string; now: number; median: number }) {
  const path = sparkPath(mint);
  const query = useQuery({
    queryKey: ["series", path],
    queryFn: ({ signal }) => apiClient<Series>(path, { signal }),
  });
  const hydrated = useHydrated();
  const data = hydrated ? query.data : undefined;
  const days = dailyVolumes(data);
  if (days.length < 2) return null;
  const values = [...days, now];
  const tones: Tone[] = values.map((_, i) => (i === values.length - 1 ? "series" : "mid"));
  return (
    <div>
      <div className="h-16">
        <MiniBars
          values={values}
          tones={tones}
          reference={median}
          label={`Daily volume for the last ${days.length} days and the last 24 hours (${formatUsd(now)}), against a ${formatUsd(median)} median`}
        />
      </div>
      <SegLegend left={`${days.length} days`} middle="line = median" right="now" />
    </div>
  );
}
