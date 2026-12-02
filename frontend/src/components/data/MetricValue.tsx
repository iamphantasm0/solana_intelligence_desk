import { DASH } from "@/lib/format";

const REASONS: Record<string, string> = {
  data_unavailable: "Market data temporarily unavailable",
  indicators_pending: "Indicators coming soon",
  not_listed_on_coingecko: "Not listed on CoinGecko",
  insufficient_history: "Not enough history yet (needs 3+ days)",
  zero_baseline: "The typical daily volume is zero, so there is nothing to compare with",
  baseline_too_low: "The typical daily volume is below $10,000, so a comparison would be misleading",
  baseline_stale: "The volume history is out of date",
  top_pool_changed: "The top pool changed, so the comparison history restarted",
  no_liquidity: "No liquidity reported",
  no_pools: "No pools found",
  no_sells: "No sells in the last 24 hours",
  not_meaningful_for_base_asset: "Not meaningful for SOL, the base asset of most pools",
};

export function reasonText(reason: string | null | undefined): string | undefined {
  if (!reason) return undefined;
  return REASONS[reason] ?? reason.replaceAll("_", " ");
}

type Props = {
  value: number | null | undefined;
  format: (n: number | null | undefined) => string;
  /** Why the value is missing; shown as a tooltip when value is null. */
  reason?: string | null;
  className?: string;
};

export function MetricValue({ value, format, reason, className }: Props) {
  const text = format(value);
  if (text === DASH) {
    const why = reasonText(reason);
    return (
      <span className={className} title={why}>
        <span aria-hidden="true">{DASH}</span>
        <span className="sr-only">{why ?? "Not available"}</span>
      </span>
    );
  }
  return <span className={className}>{text}</span>;
}
