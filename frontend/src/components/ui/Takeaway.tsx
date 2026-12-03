import type { ReactNode } from "react";
import { cn } from "@/lib/cn";
import { KindChip, type Kind } from "./KindChip";

/** One-sentence takeaway led by its Fact / Analysis chip. */
export function Takeaway({ kind, children, className }: { kind: Kind; children: ReactNode; className?: string }) {
  return (
    <p className={cn("flex items-baseline gap-2 text-[14.5px] leading-[1.4] font-medium", className)}>
      <KindChip kind={kind} className="relative -top-px" />
      <span>{children}</span>
    </p>
  );
}
