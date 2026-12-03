import { AnalysisChip } from "@/components/data/AnalysisChip";
import type { Statement as StatementT } from "@/lib/api/types";
import { cn } from "@/lib/cn";

/** Facts are plain text; analysis carries the Analysis chip and a brass left rule. */
export function Statement({ statement }: { statement: StatementT }) {
  const analysis = statement.kind === "analysis";
  return (
    <li
      data-kind={statement.kind}
      className={cn(
        "report-statement py-1.5 pl-3 text-[15px] leading-relaxed",
        analysis ? "border-l-2 border-accent bg-accent-soft" : "border-l-2 border-line",
      )}
    >
      {analysis && (
        <span className="mr-2 align-middle">
          <AnalysisChip />
        </span>
      )}
      <span>{statement.text}</span>
    </li>
  );
}
