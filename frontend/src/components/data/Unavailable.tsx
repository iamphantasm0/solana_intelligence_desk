import { formatRelativeTime } from "@/lib/format";
import { cn } from "@/lib/cn";
import type { UnavailableReason } from "@/lib/api/types";

const COPY: Record<UnavailableReason, string> = {
  data_unavailable: "Market data temporarily unavailable",
  indicators_pending: "Indicators coming soon",
  not_listed_on_coingecko: "Not listed on CoinGecko",
};

type Props = {
  reason: UnavailableReason | string | null | undefined;
  lastUpdated?: string | null;
  className?: string;
};

export function Unavailable({ reason, lastUpdated, className }: Props) {
  const message = (reason && COPY[reason as UnavailableReason]) ?? COPY.data_unavailable;
  return (
    <div
      role="status"
      className={cn(
        "rounded-sm border border-dashed border-line-strong bg-sunken px-4 py-6 text-center",
        className,
      )}
    >
      <p className="text-sm text-fg">{message}</p>
      {lastUpdated && (
        <p className="mt-1 text-xs text-muted">
          Last updated {formatRelativeTime(lastUpdated)}
        </p>
      )}
    </div>
  );
}
