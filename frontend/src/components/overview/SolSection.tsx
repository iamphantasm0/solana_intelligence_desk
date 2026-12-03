import { Unavailable } from "@/components/data/Unavailable";
import { cardClass } from "@/components/ui/Card";
import { QuestionHeader } from "@/components/ui/Headings";
import type { InsightPopulation, SolRelative, SolRelativeGroup } from "@/lib/api/types";
import { formatAsOf, formatPct } from "@/lib/format";
import { cn } from "@/lib/cn";
import { GROUP_TONE, SolSwarm, SolTable } from "./SolSwarm";

function Group({ g }: { g: SolRelativeGroup }) {
  return (
    <div data-group={g.id} className="border-line px-5 pt-3.5 pb-4 max-md:[&+&]:border-t md:[&+&]:border-l">
      <h3 className="flex items-center gap-2 text-[13px] font-medium text-muted">
        <span aria-hidden="true" className="size-2.5 rounded-full" style={{ background: GROUP_TONE[g.id] }} />
        {g.label}
      </h3>
      <p className="mt-0.5">
        <span className="num text-2xl leading-[1.2] font-medium">{g.count}</span>
        <small className="ml-1.5 text-[13px] text-muted">{g.note}</small>
      </p>
      {g.top.length > 0 && (
        <ul className="mt-2.5 grid gap-[3px] text-[13px]">
          {g.top.map((r) => (
            <li key={r.mint} className="flex justify-between gap-2.5">
              <span className="truncate">{r.symbol}</span>
              <span className="num text-muted">{formatPct(r.change_24h_pct, { sign: true, digits: 1 })}</span>
            </li>
          ))}
          {g.more > 0 && <li className="text-muted">and {g.more} more</li>}
        </ul>
      )}
    </div>
  );
}

/** "Did tokens just follow SOL today?": the dot chart, its table, and the three groups. */
export function SolSection({
  data,
  population,
  asOf,
}: {
  data: SolRelative | null | undefined;
  population?: InsightPopulation;
  asOf?: string | null;
}) {
  return (
    <section aria-labelledby="sol-h" className="mt-[68px]" data-testid="sol-section">
      <QuestionHeader id="sol-h" question="Did tokens just follow SOL today?" answer={data?.answer.text} className="mb-4" />
      {!data ? (
        <Unavailable reason="data_unavailable" />
      ) : (
        <div className={cn(cardClass, "overflow-hidden")}>
          <div className="px-3 pt-3 pb-1 sm:px-5 sm:pt-4">
            <SolSwarm data={data} />
          </div>
          <SolTable data={data} />
          <div className="grid border-t border-line md:grid-cols-3">
            {data.groups.map((g) => (
              <Group key={g.id} g={g} />
            ))}
          </div>
          <div className="flex flex-wrap justify-between gap-x-[22px] gap-y-1.5 border-t border-line px-5 py-3 text-[12.5px] text-muted">
            <span>
              24h change, {data.n} tracked {data.n === 1 ? "token" : "tokens"}
              {population && population.stablecoins === "exclude" && population.stablecoins_excluded > 0
                ? ", stable-value tokens excluded"
                : ""}
              .{asOf ? ` Snapshot ${formatAsOf(asOf)}.` : ""}
            </span>
            <a href="https://www.coingecko.com" className="link-u text-fg" rel="noopener noreferrer" target="_blank">
              Data provided by CoinGecko
            </a>
          </div>
        </div>
      )}
    </section>
  );
}
