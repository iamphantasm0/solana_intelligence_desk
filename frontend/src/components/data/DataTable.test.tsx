import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { DataTable, type Column } from "./DataTable";

type Row = { id: string; a: number; b: number };
const cols: Column<Row>[] = [
  { key: "name", header: "Name", cell: (r) => r.id },
  { key: "a", header: "A", sortKey: "a", cell: (r) => r.a, numeric: true },
  { key: "b", header: "B", sortKey: "b", cell: (r) => r.b, numeric: true },
];

describe("DataTable aria-sort", () => {
  it("marks the active column and every other sortable column, never the plain ones", () => {
    render(
      <DataTable columns={cols} rows={[{ id: "x", a: 1, b: 2 }]} rowKey={(r) => r.id} sort={{ key: "a", dir: "desc" }} sortHref={(k) => `?s=${k}`} />,
    );
    expect(screen.getByRole("columnheader", { name: /^A/ })).toHaveAttribute("aria-sort", "descending");
    expect(screen.getByRole("columnheader", { name: /^B/ })).toHaveAttribute("aria-sort", "none");
    expect(screen.getByRole("columnheader", { name: "Name" })).not.toHaveAttribute("aria-sort");
  });
});
