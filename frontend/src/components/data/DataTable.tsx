import Link from "next/link";
import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

export type SortDir = "asc" | "desc";

export type Column<T> = {
  key: string;
  header: ReactNode;
  cell: (row: T) => ReactNode;
  /** Right-align with tabular numerals. */
  numeric?: boolean;
  /** Present when the column is sortable; passed to onSort / sortHref. */
  sortKey?: string;
  className?: string;
};

type Props<T> = {
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T) => string;
  caption?: string;
  sort?: { key: string; dir: SortDir };
  /** Client-driven sorting (use from a client component). */
  onSort?: (sortKey: string) => void;
  /** URL-driven sorting (works in server components): returns the href applying the sort. */
  sortHref?: (sortKey: string) => string;
  empty?: ReactNode;
  className?: string;
};

export function DataTable<T>({
  columns,
  rows,
  rowKey,
  caption,
  sort,
  onSort,
  sortHref,
  empty,
  className,
}: Props<T>) {
  return (
    <div className={cn("relative overflow-x-auto", className)}>
      <table className="tbl">
        {caption && <caption className="sr-only">{caption}</caption>}
        <thead>
          <tr>
            {columns.map((c) => {
              const active = !!sort && !!c.sortKey && sort.key === c.sortKey;
              const ariaSort = !c.sortKey
                ? undefined
                : active
                  ? sort!.dir === "asc"
                    ? "ascending"
                    : "descending"
                  : "none";
              const indicator = active ? (sort!.dir === "asc" ? "▲" : "▼") : "";
              const inner = (
                <span className={cn("inline-flex items-center gap-1", active && "text-fg")}>
                  {c.header}
                  {c.sortKey && (
                    <span aria-hidden="true" className="w-2 text-[9px] text-accent">
                      {indicator}
                    </span>
                  )}
                </span>
              );
              return (
                <th
                  key={c.key}
                  scope="col"
                  aria-sort={ariaSort}
                  data-numeric={c.numeric ? "" : undefined}
                  className={c.className}
                >
                  {c.sortKey && sortHref ? (
                    <Link href={sortHref(c.sortKey)} className="rounded-sm hover:text-fg">
                      {inner}
                    </Link>
                  ) : c.sortKey && onSort ? (
                    <button type="button" onClick={() => onSort(c.sortKey!)} className="rounded-sm hover:text-fg">
                      {inner}
                    </button>
                  ) : (
                    inner
                  )}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={rowKey(row)}>
              {columns.map((c) => (
                <td key={c.key} data-numeric={c.numeric ? "" : undefined} className={c.className}>
                  {c.cell(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {rows.length === 0 && <div className="px-5 py-8 text-center text-sm text-muted">{empty ?? "No results"}</div>}
    </div>
  );
}
