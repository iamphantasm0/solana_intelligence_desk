import { DataTable, type Column } from "@/components/data/DataTable";
import { cardClass } from "@/components/ui/Card";
import type { ReportSection as SectionT } from "@/lib/api/types";
import { DASH, formatNumber, formatUsd } from "@/lib/format";
import { Statement } from "./Statement";

type Cell = string | number | null;

export function ReportSection({ section }: { section: SectionT }) {
  const table = section.table;
  const columns: Column<Cell[]>[] =
    table?.columns.map((header, i) => ({
      key: String(i),
      header,
      numeric: i > 0,
      cell: (row) => {
        const v = row[i];
        if (v == null || v === "") return DASH;
        if (typeof v !== "number") return v;
        // Columns labelled "(USD)" hold dollar amounts; the rest are counts or ratios.
        return /\(USD\)/.test(header) ? formatUsd(v, { compact: true }) : formatNumber(v, { maximumFractionDigits: 2 });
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
            <Statement key={i} statement={s} />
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
