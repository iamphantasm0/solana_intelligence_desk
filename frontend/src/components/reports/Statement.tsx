import { KindChip } from "@/components/ui/KindChip";
import type { Statement as StatementT } from "@/lib/api/types";
import { cn } from "@/lib/cn";

/**
 * One statement, led by its Fact or Analysis chip. The same treatment is used for report
 * sections and the token page's "The read", so a fact and an analysis look the same everywhere.
 */
export function Statement({ statement, className }: { statement: StatementT; className?: string }) {
  return (
    <li
      data-kind={statement.kind}
      className={cn(
        "report-statement grid content-start justify-items-start gap-2 border-t border-line pt-3.5 text-[15.5px] leading-[1.45] sm:text-[16.5px]",
        className,
      )}
    >
      <KindChip kind={statement.kind === "analysis" ? "analysis" : "fact"} />
      <span>{statement.text}</span>
    </li>
  );
}
