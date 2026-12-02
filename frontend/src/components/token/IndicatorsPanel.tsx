import { AnalysisChip } from "@/components/data/AnalysisChip";
import { Unavailable } from "@/components/data/Unavailable";
import { Panel } from "@/components/overview/Panel";

export function IndicatorsPanel() {
  return (
    <Panel title="Indicators" aside={<AnalysisChip />} className="h-full">
      <Unavailable reason="indicators_pending" />
    </Panel>
  );
}
