import type { Metadata } from "next";
import Link from "next/link";
import { CoinGeckoAttribution } from "@/components/attribution/CoinGeckoAttribution";
import { DataTable, type Column } from "@/components/data/DataTable";
import { TokenIcon } from "@/components/data/TokenIcon";
import { Unavailable } from "@/components/data/Unavailable";
import { apiServer } from "@/lib/api/server";
import type { Page, ReportSummary } from "@/lib/api/types";
import { formatUtc } from "@/lib/report-format";

export const metadata: Metadata = { title: "Research reports" };

const PER_PAGE = 20;
const nav = "rounded-sm border border-line px-3 py-1.5 text-[13px] hover:bg-hover";
const navOff = "rounded-sm border border-line px-3 py-1.5 text-[13px] text-faint";

const columns: Column<ReportSummary>[] = [
  {
    key: "title",
    header: "Report",
    cell: (r) => (
      <Link href={`/reports/${r.slug}`} className="flex items-center gap-2.5 hover:underline">
        <TokenIcon src={r.subject.image_url} symbol={r.subject.symbol} />
        <span className="min-w-0">
          <span className="block font-medium">{r.title}</span>
          <span className="block text-xs text-muted">{r.subject.symbol}</span>
        </span>
      </Link>
    ),
  },
  { key: "generated", header: "Generated", cell: (r) => formatUtc(r.generated_at) },
  { key: "as_of", header: "Data as of", cell: (r) => formatUtc(r.data_as_of) },
];

export default async function ReportsPage({ searchParams }: PageProps<"/reports">) {
  const raw = Number((await searchParams).page);
  const page = Number.isInteger(raw) && raw >= 1 ? raw : 1;
  const res = await apiServer<Page<ReportSummary>>(`/api/v1/reports?page=${page}&per_page=${PER_PAGE}`, {
    revalidate: 30,
  });
  const href = (p: number) => (p <= 1 ? "/reports" : `/reports?page=${p}`);
  return (
    <div className="space-y-5">
      <h1 className="text-3xl">Research reports</h1>
      {!res.ok ? (
        <Unavailable reason="data_unavailable" />
      ) : (
        <>
          <DataTable
            caption="Research reports, newest first"
            columns={columns}
            rows={res.data.items}
            rowKey={(r) => r.slug}
            className="rounded-sm border border-line bg-raised"
            empty="No reports yet. Open any token and choose Generate research report."
          />
          {res.data.total > PER_PAGE && (
            <nav aria-label="Pagination" className="flex items-center gap-3">
              {page > 1 ? (
                <Link href={href(page - 1)} className={nav}>
                  ← Previous
                </Link>
              ) : (
                <span className={navOff}>← Previous</span>
              )}
              <span className="text-[13px] text-muted">
                Page {page} of {Math.max(1, Math.ceil(res.data.total / PER_PAGE))}
              </span>
              {page * PER_PAGE < res.data.total ? (
                <Link href={href(page + 1)} className={nav}>
                  Next →
                </Link>
              ) : (
                <span className={navOff}>Next →</span>
              )}
            </nav>
          )}
        </>
      )}
      <CoinGeckoAttribution variant="inline" onchain />
    </div>
  );
}
