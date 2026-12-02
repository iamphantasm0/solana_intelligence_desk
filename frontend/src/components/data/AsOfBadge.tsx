import { formatAsOf } from "@/lib/format";
import { cn } from "@/lib/cn";

type Props = { asOf: string | null | undefined; stale?: boolean; className?: string };

/** Freshness marker. Fresh: "as of 12:04 UTC". Stale: a visible warning state. */
export function AsOfBadge({ asOf, stale = false, className }: Props) {
  const time = formatAsOf(asOf);
  return (
    <span
      data-stale={stale ? "true" : "false"}
      title={
        stale
          ? "Upstream data is older than usual. Values are shown with their original timestamp."
          : "Time of the last data refresh (UTC)."
      }
      className={cn(
        "inline-flex items-center gap-1.5 rounded-sm border px-1.5 py-0.5 text-xs whitespace-nowrap",
        stale ? "border-warn/50 bg-warn/10 text-warn" : "border-line text-muted",
        className,
      )}
    >
      <span
        aria-hidden="true"
        className={cn("size-1.5 rounded-full", stale ? "bg-warn" : "bg-pos")}
      />
      {stale && <span className="font-medium">Stale</span>}
      <span>as of {time}</span>
    </span>
  );
}
