import Link from "next/link";
import { CoinGeckoAttribution } from "@/components/attribution/CoinGeckoAttribution";
import { AsOfBadge } from "@/components/data/AsOfBadge";
import { ChangePill } from "@/components/data/ChangePill";
import { MetricValue } from "@/components/data/MetricValue";
import { TokenIcon } from "@/components/data/TokenIcon";
import { Unavailable } from "@/components/data/Unavailable";
import { Card } from "@/components/ui/Card";
import { QuestionHeader } from "@/components/ui/Headings";
import { formatUsd, formatVsMedian } from "@/lib/format";
import type { Section, TokenRow } from "@/lib/api/types";

function answer(rows: TokenRow[] | null | undefined): string | undefined {
  if (rows == null) return undefined;
  if (rows.length === 0) return "No tracked token is trading at twice its usual daily volume right now.";
  return rows.length === 1
    ? "1 tracked token traded at least twice its usual daily volume."
    : `${rows.length} tracked tokens traded at least twice their usual daily volume.`;
}

/** Question section: which tokens trade far above their own 7-day median volume. */
export function UnusualVolume({ section }: { section: Section<TokenRow[]> }) {
  const rows = section.data;
  const maxV = Math.max(1e-9, ...(rows ?? []).map((t) => t.indicators?.volume_vs_median?.value ?? 0));
  return (
    <section aria-labelledby="q-unusual" className="grid items-start gap-x-10 gap-y-5 lg:grid-cols-[minmax(0,4fr)_minmax(0,8fr)]">
      <QuestionHeader
        id="q-unusual"
        question="Where is trading unusually active?"
        answer={answer(rows)}
        note="Unusual means 24h volume at least double the token's own 7-day median, with at least $100k traded. Analysis, not advice."
      />
      <Card
        flush
        aside={section.as_of ? <AsOfBadge asOf={section.as_of} stale={section.stale} /> : undefined}
        footer={<CoinGeckoAttribution variant="inline" onchain />}
      >
        {rows == null ? (
          <div className="space-y-2 px-[18px] pb-4">
            <Unavailable reason={section.reason} lastUpdated={section.as_of} />
            {section.reason === "indicators_pending" && (
              <p className="text-center text-xs text-muted">
                Tokens whose 24h volume is far above their own 7-day median will be listed here once volume baselines
                have built up.
              </p>
            )}
          </div>
        ) : rows.length === 0 ? (
          <p className="px-5 py-8 text-center text-sm text-muted">No unusual volume right now</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="tbl">
              <caption className="sr-only">Tokens with unusual 24h volume</caption>
              <thead>
                <tr>
                  <th scope="col">Token</th>
                  <th scope="col" data-numeric="">
                    Volume vs usual
                  </th>
                  <th scope="col" data-numeric="">
                    24h volume
                  </th>
                  <th scope="col" data-numeric="">
                    24h
                  </th>
                  <th scope="col" data-numeric="">
                    On-chain liquidity
                  </th>
                </tr>
              </thead>
              <tbody>
                {rows.map((t) => {
                  const v = t.indicators?.volume_vs_median?.value;
                  return (
                    <tr key={t.mint}>
                      <td>
                        <Link href={`/token/${t.mint}`} className="flex items-center gap-2.5 hover:underline">
                          <TokenIcon src={t.image_url ?? t.market?.image_url} symbol={t.symbol} />
                          <span className="font-semibold">{t.symbol}</span>
                          <span className="max-w-[10rem] truncate text-[12.5px] text-muted">{t.name}</span>
                        </Link>
                      </td>
                      <td data-numeric="">
                        <span className="inline-flex items-center justify-end gap-2.5">
                          <span>{formatVsMedian(v)}</span>
                          {v != null && v > 0 && (
                            <i
                              aria-hidden="true"
                              className="inline-block h-2 rounded-r bg-series"
                              style={{ width: `${Math.max(4, (v / maxV) * 64)}px` }}
                            />
                          )}
                        </span>
                      </td>
                      <td data-numeric="">{formatUsd(t.market?.volume_24h_usd ?? t.onchain?.top_pool?.volume_24h_usd)}</td>
                      <td data-numeric="">
                        <ChangePill value={t.market?.change_24h_pct} digits={1} />
                      </td>
                      <td data-numeric="">
                        <MetricValue value={t.onchain?.liquidity_usd} format={formatUsd} reason="data_unavailable" />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </section>
  );
}
