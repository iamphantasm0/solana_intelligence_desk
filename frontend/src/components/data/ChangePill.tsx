import { DASH, formatPct } from "@/lib/format";
import { cn } from "@/lib/cn";

type Props = { value: number | null | undefined; digits?: number; className?: string };

/** Percentage change. Meaning is carried by arrow and sign as well as colour. */
export function ChangePill({ value, digits = 2, className }: Props) {
  if (value == null || !Number.isFinite(value)) {
    return <span className={cn("text-faint", className)}>{DASH}</span>;
  }
  const rounded = Number(Math.abs(value).toFixed(digits));
  const dir = rounded === 0 ? "flat" : value > 0 ? "up" : "down";
  const arrow = dir === "up" ? "▲" : dir === "down" ? "▼" : "■";
  return (
    <span
      data-direction={dir}
      className={cn(
        "inline-flex items-center gap-1 rounded-sm px-1.5 py-px text-[13px] whitespace-nowrap",
        dir === "up" && "bg-pos-soft text-pos",
        dir === "down" && "bg-neg-soft text-neg",
        dir === "flat" && "bg-hover text-muted",
        className,
      )}
    >
      <span aria-hidden="true" className="text-[9px] leading-none">
        {arrow}
      </span>
      <span>{formatPct(value, { sign: true, digits })}</span>
    </span>
  );
}
