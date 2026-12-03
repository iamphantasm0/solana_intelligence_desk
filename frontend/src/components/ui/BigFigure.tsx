import type { ReactNode } from "react";
import { cn } from "@/lib/cn";
import { cardClass } from "./Card";

type Props = {
  /** What the figure is ("Price", "24h volume, all markets"). */
  label: ReactNode;
  /** Source label on the right ("CoinGecko"). */
  source?: ReactNode;
  /** The figure itself, already formatted. */
  value: ReactNode;
  /** Change or qualifier line under the figure (muted). */
  sub?: ReactNode;
  /** Context line, e.g. a rank among tracked tokens. Backend-provided; omitted when absent. */
  context?: ReactNode;
  /** Visual at the foot of the card: a sparkline (bleeds to the edges) or inset bars. */
  viz?: ReactNode;
  /** "bleed": sparkline runs edge to edge. "inset": padded bars. */
  vizMode?: "bleed" | "inset";
  className?: string;
};

/** Big figure card: label and source, a large mono figure, its change, and a small visual. */
export function BigFigure({ label, source, value, sub, context, viz, vizMode = "bleed", className }: Props) {
  return (
    <article className={cn(cardClass, "flex flex-col overflow-hidden px-[18px] pt-4", viz ? "min-h-[176px] sm:min-h-[214px]" : "pb-4", className)}>
      <div className="flex justify-between gap-2.5 text-[13px] text-muted">
        <h3 className="font-normal">{label}</h3>
        {source && <span className="text-xs whitespace-nowrap">{source}</span>}
      </div>
      <div className="num mt-1.5 text-[28px] leading-[1.15] font-medium tracking-[-0.03em] break-words sm:text-[32px]">
        {value}
      </div>
      {sub && <div className="text-[13px] text-muted">{sub}</div>}
      {context && <div className="mt-2 text-[13px] text-fg">{context}</div>}
      {viz && (
        <div
          className={cn(
            "mt-auto",
            vizMode === "bleed" ? "-mx-[18px] h-[74px] pt-2.5" : "mb-3.5 h-14 pt-2.5",
          )}
        >
          {viz}
        </div>
      )}
    </article>
  );
}
