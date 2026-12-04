import { KindChip } from "@/components/ui/KindChip";
import type { EvidenceItem, Statement as StatementT } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { EvidenceRow } from "./EvidenceList";

/**
 * One statement, led by its Fact or Analysis chip. The same treatment is used for report
 * sections and the token page's "The read", so a fact and an analysis look the same everywhere.
 */
export function Statement({
  statement,
  className,
  evidence,
}: {
  statement: StatementT;
  className?: string;
  /** The report's evidence by id; a statement with ids in it gets an "Evidence (n)" toggle. */
  evidence?: Map<string, EvidenceItem>;
}) {
  const quoted = (statement.evidence ?? []).some((id) => id.startsWith("quote:"));
  const items = (statement.evidence ?? []).flatMap((id) => {
    const item = evidence?.get(id);
    return item ? [item] : [];
  });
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
      {quoted && (
        // Shown in print too: a Jupiter figure always carries its provenance.
        <span data-testid="jupiter-label" className="text-[12.5px] text-muted">
          Quote by Jupiter: an estimate, not a guaranteed fill
        </span>
      )}
      {items.length > 0 && (
        // Native <details>: works without JavaScript. Hidden in print, where the Evidence section
        // lists everything expanded.
        <details data-print="hide" className="evidence-toggle w-full text-[13px] text-muted">
          <summary className="w-fit cursor-pointer rounded-sm hover:text-fg">Evidence ({items.length})</summary>
          <ul className="mt-2 grid gap-2 border-l border-line pl-3">
            {items.map((e) => (
              <EvidenceRow key={e.id} item={e} />
            ))}
          </ul>
        </details>
      )}
    </li>
  );
}
