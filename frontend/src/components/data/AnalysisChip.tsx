/** Marks computed indicators. They are analysis, never safety or investment signals. */
export function AnalysisChip() {
  return (
    <span
      title="Computed from market data and defined on the Methodology page. Not a safety or investment signal."
      className="inline-flex items-center rounded-sm border border-accent/40 bg-accent-soft px-1.5 py-px text-[11px] font-medium text-accent"
    >
      Analysis
    </span>
  );
}
