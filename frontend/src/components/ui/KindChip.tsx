import { cn } from "@/lib/cn";

export type Kind = "fact" | "analysis";

const TITLE: Record<Kind, string> = {
  fact: "Read directly from the data",
  analysis: "Computed from market data and defined on the Methodology page. Not a safety or investment signal.",
};

/**
 * Marks a statement as a Fact (read directly from the data) or Analysis (an interpretation
 * computed from it). Used everywhere a fact or an analysis appears, so they look the same.
 */
export function KindChip({ kind, className }: { kind: Kind; className?: string }) {
  const analysis = kind === "analysis";
  return (
    <span
      title={TITLE[kind]}
      data-chip={kind}
      className={cn(
        "inline-flex h-5 flex-none items-center gap-[5px] rounded-full border px-2 text-[11.5px] leading-none font-medium whitespace-nowrap",
        analysis ? "border-accent/45 text-accent" : "border-line text-muted",
        className,
      )}
    >
      {analysis && <span aria-hidden="true" className="size-[5px] rounded-full bg-accent" />}
      {analysis ? "Analysis" : "Fact"}
    </span>
  );
}
