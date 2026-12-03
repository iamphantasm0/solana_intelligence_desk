import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { CoinGeckoAttribution } from "@/components/attribution/CoinGeckoAttribution";
import { Unavailable } from "@/components/data/Unavailable";
import { TokenIcon } from "@/components/data/TokenIcon";
import { ReportSection } from "@/components/reports/ReportSection";
import { ShareBar } from "@/components/reports/ShareBar";
import { apiServer } from "@/lib/api/server";
import type { StoredReport } from "@/lib/api/types";
import { formatUtc } from "@/lib/report-format";
import { shortAddress } from "@/lib/format";

const COMPONENT_LABELS: Record<string, string> = {
  token_detail: "Token details and market data",
  price_chart_30d: "30-day price chart",
  pools: "Liquidity pools",
};

const fetchReport = (slug: string) =>
  apiServer<StoredReport>(`/api/v1/reports/${encodeURIComponent(slug)}`, { revalidate: 3600 });

export async function generateMetadata({ params }: PageProps<"/reports/[slug]">): Promise<Metadata> {
  const { slug } = await params;
  const res = await fetchReport(slug);
  if (!res.ok) return { title: "Report not found" };
  const p = res.data.payload;
  const title = `${p.title} — Solana Intelligence Desk`;
  const firstFact = p.sections
    .flatMap((s) => s.statements)
    .find((s) => s.kind === "fact");
  const description = firstFact?.text ?? `Research report on ${p.subject.name} (${p.subject.symbol}), a Solana token.`;
  return {
    title: { absolute: title },
    description,
    openGraph: { title, description, type: "article", url: `/reports/${slug}` },
    twitter: { card: "summary" },
  };
}

export default async function ReportPage({ params }: PageProps<"/reports/[slug]">) {
  const { slug } = await params;
  const res = await fetchReport(slug);
  if (!res.ok) {
    if (res.status === 404) notFound();
    return (
      <div className="mx-auto max-w-lg space-y-3 py-12">
        <Unavailable reason="data_unavailable" />
      </div>
    );
  }
  const p = res.data.payload;
  const s = p.subject;
  return (
    <article className="mx-auto max-w-3xl space-y-8">
      <header className="space-y-4">
        <h1 className="text-4xl leading-tight">{p.title}</h1>
        <div className="flex flex-wrap items-center gap-3">
          <TokenIcon src={s.image_url} symbol={s.symbol} size={32} eager />
          <Link href={`/token/${s.mint}`} className="text-accent hover:underline">
            {s.name} <span className="text-muted">{s.symbol}</span>
          </Link>
          <span title={s.mint} className="font-mono text-xs text-muted">
            {shortAddress(s.mint, 6, 6)}
          </span>
        </div>
        <div className="space-y-1 text-[13px] text-muted">
          <p>Generated {formatUtc(p.generated_at)}</p>
          <p>
            Data as of {formatUtc(p.data_as_of)}
            {" · "}
            <Link href="/methodology" className="underline decoration-line-strong underline-offset-2 hover:text-fg">
              Methodology v{p.methodology_version}
            </Link>
          </p>
          <details className="text-xs">
            <summary className="cursor-pointer hover:text-fg">Data timestamps by component</summary>
            <ul className="mt-1 space-y-0.5 pl-4">
              {Object.entries(p.components_as_of).map(([k, v]) => (
                <li key={k}>
                  {COMPONENT_LABELS[k] ?? k.replaceAll("_", " ")}: {formatUtc(v)}
                </li>
              ))}
            </ul>
          </details>
        </div>
        <ShareBar path={`/reports/${slug}`} title={p.title} />
      </header>

      {p.sections.map((sec) => (
        <ReportSection key={sec.id} section={sec} />
      ))}

      <section aria-labelledby="sources-h" className="report-section space-y-2">
        <h2 id="sources-h" className="text-2xl">
          Sources
        </h2>
        <ul className="space-y-1 text-[13px] text-muted">
          {Object.entries(p.sources).map(([k, v]) => (
            <li key={k}>
              <span className="text-fg">{k.replaceAll("_", " ")}</span>: {v}
            </li>
          ))}
        </ul>
        <CoinGeckoAttribution variant="inline" onchain />
        <p className="text-[13px] font-medium text-muted">
          Not financial advice. Analysis statements are computed from public market data and are not safety ratings.
        </p>
      </section>
    </article>
  );
}
