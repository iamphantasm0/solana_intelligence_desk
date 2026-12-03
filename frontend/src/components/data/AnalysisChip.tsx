import { KindChip } from "@/components/ui/KindChip";

/** Marks computed indicators. They are analysis, never safety or investment signals. */
export function AnalysisChip({ className }: { className?: string }) {
  return <KindChip kind="analysis" className={className} />;
}
