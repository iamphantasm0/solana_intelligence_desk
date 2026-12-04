import { DataTable, type Column } from "@/components/data/DataTable";
import { cardClass } from "@/components/ui/Card";
import type { EvidenceItem, ReportSection as SectionT } from "@/lib/api/types";
import { DASH, formatDex, formatNumber, formatUsdCompact } from "@/lib/format";
import { Statement } from "./Statement";

type Cell = string | number | null;

/**
 * Schema v2 reports open with a "summary" section: the token's read at generation time. It is set
 * as a card, like "The read" on the token page. v1 reports have no such section and render as before.
 */
function SummarySection({ section, evidence }: { section: SectionT; evidence?: Map<string, EvidenceItem> }) {
  return (
    <section
      aria-labelledby={`sec-${section.id}`}
      data-section="summary"
      className={`report-section ${cardClass} space-y-4 px-[18px] py-[18px] sm:px-6 sm:py-[22px]`}
    >
      <h2 id={`sec-${section.id}`} className="font-serif text-[28px] leading-[1.12] sm:text-[32px]">
        {section.heading}
      </h2>
      <ul className="grid gap-x-8 gap-y-[18px] md:grid-cols-2">
        {section.statements.map((s, i) => (
          <Statement key={i} statement={s} evidence={evidence} />
        ))}
      </ul>
    </section>
  );
}

export function ReportSection({ section, evidence }: { section: SectionT; evidence?: Map<string, EvidenceItem> }) {
  if (section.id === "summary" && section.statements.length > 0 && !section.table) return <SummarySection section={section} evidence={evidence} />;
  const table = section.table;
  const columns: Column<Cell[]>[] =
    table?.columns.map((header, i) => ({
      key: String(i),
      header,
      numeric: i > 0,
      cell: (row) => {
        const v = row[i];
        if (v == null || v === "") return DASH;
        // Older reports stored the raw DEX id ("raydium-clmm"); show its display name.
        if (typeof v !== "number") return header === "DEX" ? (formatDex(v) ?? v) : v;
        // Columns labelled "(USD)" hold dollar amounts; the rest are counts or ratios.
        return /\(USD\)/.test(header) ? formatUsdCompact(v) : formatNumber(v, { maximumFractionDigits: 2 });
      },
    })) ?? [];

  return (
    <section aria-labelledby={`sec-${section.id}`} className="report-section space-y-4">
      <h2 id={`sec-${section.id}`} className="font-serif text-[28px] leading-[1.12] sm:text-[32px]">
        {section.heading}
      </h2>
      {section.statements.length > 0 && (
        <ul className="grid gap-4">
          {section.statements.map((s, i) => (
            <Statement key={i} statement={s} evidence={evidence} />
          ))}
        </ul>
      )}
      {table && (
        <DataTable
          caption={section.heading}
          columns={columns}
          rows={table.rows}
          rowKey={(r) => r.map(String).join("|")}
          className={`${cardClass} py-1`}
        />
      )}
    </section>
  );
}
