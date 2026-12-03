import { formatAsOf } from "@/lib/format";
import { cn } from "@/lib/cn";

type Props = { asOf: string | null | undefined; stale?: boolean; className?: string };

/** Freshness marker. Fresh: "as of 12:04 UTC" in muted text. Stale: a visible flag. */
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
        "inline-flex items-center gap-1.5 text-xs whitespace-nowrap",
        stale ? "rounded-md border border-line bg-raised px-2 py-px text-fg" : "text-muted",
        className,
      )}
    >
      {stale && <span aria-hidden="true" className="size-1.5 rotate-45 rounded-[1px] border-[1.5px] border-muted" />}
      {stale && <span className="font-semibold">Stale</span>}
      <span>as of {time}</span>
    </span>
  );
}
