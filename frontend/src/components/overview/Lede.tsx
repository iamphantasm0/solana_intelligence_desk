import { CoinGeckoAttribution } from "@/components/attribution/CoinGeckoAttribution";
import { Flag } from "@/components/ui/Flag";
import type { OverviewInsights, Section } from "@/lib/api/types";
import { formatAsOf } from "@/lib/format";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const day = (iso: string) => {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "" : `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()}`;
};

/** When each half of the page's data was taken: "Market data at 08:27 UTC, on-chain data at 08:24 UTC, 3 Dec 2026." */
export function asOfLine(marketAsOf: string | null | undefined, onchainAsOf: string | null | undefined): string | null {
  const parts: string[] = [];
  if (marketAsOf) parts.push(`Market data at ${formatAsOf(marketAsOf)}`);
  if (onchainAsOf) parts.push(`${parts.length ? "on-chain" : "On-chain"} data at ${formatAsOf(onchainAsOf)}`);
  const date = marketAsOf ?? onchainAsOf;
  return parts.length ? `${parts.join(", ")}, ${day(date!)}.` : null;
}

/**
 * The day's headline in serif, its subline, the gradient hairline, data times with sources and the
 * population the sentences count. The page's h1 stays "Solana ecosystem overview" for assistive tech
 * and tests; the headline sentence is the visible lead.
 */
export function Lede({
  insights,
  onchainAsOf,
}: {
  insights: Section<OverviewInsights> | null;
  onchainAsOf?: string | null;
}) {
  const d = insights?.data;
  const headline = d?.headline?.text;
  const when = asOfLine(insights?.as_of, onchainAsOf);
  return (
    <section aria-labelledby="page-h" className="mt-8 mb-10 max-w-[1010px] sm:mt-[52px]">
      <p data-testid="hook" className="mb-3 text-[15px] font-semibold text-accent">
        What do a Solana token&apos;s numbers actually mean?{" "}
        <span className="font-normal text-muted">Plain sentences, each with its evidence.</span>
      </p>
      <h1 id="page-h" className={headline ? "sr-only" : "font-serif text-[34px] leading-[1.08] sm:text-[42px] lg:text-[54px]"}>
        Solana ecosystem overview
      </h1>
      {headline && (
        <p
          data-testid="headline"
          className="font-serif text-[34px] leading-[1.08] tracking-[-0.01em] text-balance sm:text-[42px] lg:text-[54px]"
        >
          {headline}
        </p>
      )}
      {d?.subline && <p className="mt-3.5 max-w-[72ch] text-base text-muted">{d.subline.text}</p>}
      {!d && (
        <p className="mt-3.5 max-w-[72ch] text-base text-muted">
          SOL, market breadth, unusual volume and trending pools across the Solana tokens this desk tracks.
        </p>
      )}
      <div aria-hidden="true" className="mt-6 mb-3 h-px w-[132px]" style={{ background: "var(--grad)" }} />
      <div className="flex flex-wrap items-center gap-x-[22px] gap-y-1.5 text-[12.5px] text-muted">
        {insights?.stale && (
          <Flag title="Upstream data is older than usual. Values are shown with their original timestamp.">
            <span data-stale="true">Stale</span>
          </Flag>
        )}
        {when && <span>{when}</span>}
        <CoinGeckoAttribution variant="inline" onchain />
      </div>
      {d && (
        <p className="mt-1.5 text-[12.5px] text-muted" data-testid="population">
          Counts cover {d.population.label}.
        </p>
      )}
    </section>
  );
}
