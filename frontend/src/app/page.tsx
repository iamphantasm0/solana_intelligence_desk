import type { Metadata } from "next";
import { Unavailable } from "@/components/data/Unavailable";
import { GlanceTiles } from "@/components/overview/GlanceTiles";
import { Lede, asOfLine } from "@/components/overview/Lede";
import { MoneySection, PoolsSection, UnusualSection } from "@/components/overview/QuestionSections";
import { ReadingCards } from "@/components/overview/ReadingCards";
import { SectionBoundary } from "@/components/overview/SectionBoundary";
import { SolSection } from "@/components/overview/SolSection";
import { StablecoinToggle, stablecoinMode } from "@/components/overview/StablecoinToggle";
import { BandHeader } from "@/components/ui/Headings";
import { apiServer } from "@/lib/api/server";
import type { Overview } from "@/lib/api/types";

const HOOK = "What do a Solana token's numbers actually mean?";
const HOOK_DESC =
  "SID turns CoinGecko market and on-chain data into plain sentences, each with its evidence: volume against normal, who is trading, and what selling would return.";

export const metadata: Metadata = {
  title: { absolute: `Solana Intelligence Desk: ${HOOK}` },
  description: HOOK_DESC,
  openGraph: { title: `Solana Intelligence Desk: ${HOOK}`, description: HOOK_DESC, type: "website", url: "/" },
};

/*
 * The overview reads top to bottom as the mockup does: the day's headline, "At a glance" tiles,
 * "Did tokens just follow SOL today?", the nine reading cards, then the unusual, money and pools
 * questions. Every sentence and the number beside it come from `insights`, so they agree.
 */
export default async function Home({ searchParams }: PageProps<"/">) {
  const mode = stablecoinMode((await searchParams).stablecoins);
  const res = await apiServer<Overview>(`/api/v1/overview${mode === "include" ? "?stablecoins=include" : ""}`);
  if (!res.ok) {
    return (
      <div className="mt-8 sm:mt-[52px]">
        <h1 id="page-h" className="font-serif text-[34px] leading-[1.08] sm:text-[42px] lg:text-[54px]">
          Solana ecosystem overview
        </h1>
        <Unavailable reason="data_unavailable" className="mt-8" />
      </div>
    );
  }
  const ov = res.data;
  const insights = ov.insights;
  const d = insights?.data;
  const onchainAsOf = ov.trending_pools?.as_of ?? ov.sol?.data?.onchain_as_of ?? null;

  return (
    <div>
      <Lede insights={insights} onchainAsOf={onchainAsOf} />

      <section aria-labelledby="glance-h">
        <BandHeader id="glance-h" title="At a glance" aside={d ? <StablecoinToggle population={d.population} /> : undefined} />
        <SectionBoundary title="At a glance">
          {d ? <GlanceTiles glance={d.glance} /> : <Unavailable reason={insights?.reason ?? "data_unavailable"} />}
        </SectionBoundary>
      </section>

      <SectionBoundary title="Did tokens just follow SOL today?">
        <SolSection data={d?.sol_relative} population={d?.population} asOf={insights?.as_of} />
      </SectionBoundary>

      <SectionBoundary title="Market and on-chain readings">
        <ReadingCards
          insights={insights}
          sol={ov.sol?.data}
          gainers={ov.gainers?.data}
          losers={ov.losers?.data}
          asOf={asOfLine(insights?.as_of ?? ov.as_of, onchainAsOf)}
        />
      </SectionBoundary>

      <SectionBoundary title="Where is trading unusually active?">
        <UnusualSection data={d?.unusual} />
      </SectionBoundary>
      <SectionBoundary title="Where is the money trading?">
        <MoneySection data={d?.money} />
      </SectionBoundary>
      <SectionBoundary title="Which pools are trending?">
        <PoolsSection data={d?.pools} />
      </SectionBoundary>
    </div>
  );
}
