import { render, screen, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import type { OverviewInsights, Section, SolRelative, SolRelativeRow } from "@/lib/api/types";
import { GlanceTiles } from "./GlanceTiles";
import { MoneySection, PoolsSection, UnusualSection, poolAge } from "./QuestionSections";
import { ReadingCards, histogram } from "./ReadingCards";
import { SolSection } from "./SolSection";
import { SolTable } from "./SolSwarm";
import { StablecoinToggle, stablecoinMode } from "./StablecoinToggle";
import { layoutSwarm } from "./swarm-layout";

vi.mock("next/form", () => ({
  default: ({ children, action, className }: { children: ReactNode; action: string; className?: string }) => (
    <form action={action} className={className}>
      {children}
    </form>
  ),
}));
vi.mock("@/components/token/TokenSparkline", () => ({ TokenSparkline: () => null }));

const row = (symbol: string, change: number, sol: number): SolRelativeRow => {
  const rel = change - sol;
  return {
    mint: `${symbol}-mint`,
    symbol,
    change_24h_pct: change,
    rel_pts: rel,
    group: rel > 2 ? "above" : rel < -2 ? "below" : "with",
  };
};

const SOL = -4;
const rows = [row("AAA", -12, SOL), row("BBB", -7, SOL), row("CCC", -4.5, SOL), row("DDD", -3, SOL), row("EEE", 1, SOL), row("FFF", 6, SOL)];
const solRel: SolRelative = {
  day: "down",
  sol_change_24h_pct: SOL,
  band_pts: 2,
  n: rows.length,
  lead: "Partly.",
  answer: { kind: "analysis", text: "Partly. Two moved with SOL; 2 held up better and 2 fell further.", refs: [], evidence: [] },
  rows,
  groups: [
    { id: "below", label: "Fell further than SOL", note: "more than 2 pts below", count: 2, top: [rows[0], rows[1]], more: 0 },
    { id: "with", label: "Moved with SOL", note: "within 2 pts", count: 2, top: [rows[2], rows[3]], more: 0 },
    { id: "above", label: "Held up better than SOL", note: "more than 2 pts above", count: 2, top: [rows[4]], more: 1 },
  ],
};

const population = {
  label: "6 tracked tokens besides SOL, 2 stable-value tokens excluded",
  movers: 6,
  stablecoins: "exclude",
  stablecoins_detected: 2,
  stablecoins_excluded: 2,
  tokens: 7,
  tracked_tokens: 9,
} as OverviewInsights["population"];

const insights: OverviewInsights = {
  population,
  headline: { kind: "fact", text: "SOL is down 4.0% today, and 4 of 6 tracked tokens fell with it.", refs: [], evidence: [] },
  subline: null,
  glance: { breadth: null, concentration: null, unusual: null, liquidity: null },
  sol_relative: solRel,
  unusual: null,
  money: null,
  pools: null,
  cards: [
    { id: "sol_volume", statement: { kind: "analysis", text: "Volume is 1.4× a usual day: busier than usual.", refs: [], evidence: [] } },
    { id: "biggest_loss", statement: { kind: "fact", text: "1 of 6 tracked tokens lost more than 10% today.", refs: [], evidence: [] } },
  ],
};
const section = (d: OverviewInsights | null): Section<OverviewInsights> => ({ data: d, stale: false, as_of: "2026-12-03T08:00:00Z" });

describe("SOL dot chart", () => {
  it("lays out one dot per token and labels the extremes", () => {
    const L = layoutSwarm(rows, SOL, 2, 900);
    expect(L.dots).toHaveLength(rows.length);
    const labelled = L.labels.map((l) => l.dot.row.symbol).sort();
    expect(labelled).toEqual(["AAA", "BBB", "EEE", "FFF"]);
    expect(L.band[0]).toBeLessThan(L.solX);
    expect(L.band[1]).toBeGreaterThan(L.solX);
    // Dots sit left of SOL when the token fell further, right when it held up.
    const x = (s: string) => L.dots.find((d) => d.row.symbol === s)!.cx;
    expect(x("AAA")).toBeLessThan(L.band[0]);
    expect(x("FFF")).toBeGreaterThan(L.band[1]);
    for (const d of L.dots) {
      expect(d.cx).toBeGreaterThanOrEqual(0);
      expect(d.cx).toBeLessThanOrEqual(900);
    }
  });

  it("never draws overlapping labels when the extremes bunch together", () => {
    // CARDS and CBBTC sit a pixel apart at the top end: the case seen on the real overview.
    const bunched = [
      row("LOW1", -14, SOL),
      row("LOW2", -13.9, SOL),
      row("MID", -4, SOL),
      row("CARDS", 9.9, SOL),
      row("CBBTC", 10, SOL),
      ...Array.from({ length: 30 }, (_, i) => row(`T${i}`, -6 + (i % 10) * 0.8, SOL)),
    ];
    const L = layoutSwarm(bunched, SOL, 2, 900);
    expect(L.labels.length).toBeGreaterThanOrEqual(2);
    for (let i = 0; i < L.labels.length; i++) {
      for (let j = i + 1; j < L.labels.length; j++) {
        const a = L.labels[i].box;
        const b = L.labels[j].box;
        const overlap = a.x0 < b.x1 && b.x0 < a.x1 && a.y0 < b.y1 && b.y0 < a.y1;
        expect(overlap, `${L.labels[i].dot.row.symbol} overlaps ${L.labels[j].dot.row.symbol}`).toBe(false);
      }
    }
    // The single most extreme token on each side is always named.
    const named = L.labels.map((l) => l.dot.row.symbol);
    expect(named).toContain("LOW1");
    expect(named).toContain("CBBTC");
    for (const l of L.labels) {
      expect(l.box.x0).toBeGreaterThanOrEqual(0);
      expect(l.box.x1).toBeLessThanOrEqual(900);
    }
  });

  it("labels one extreme per side on narrow screens", () => {
    expect(layoutSwarm(rows, SOL, 2, 340).labels.map((l) => l.dot.row.symbol).sort()).toEqual(["AAA", "FFF"]);
  });

  it("shows the three groups with counts and their top tokens", () => {
    render(<SolSection data={solRel} population={population} asOf="2026-12-03T08:00:00Z" />);
    expect(screen.getByRole("heading", { level: 2, name: "Did tokens just follow SOL today?" })).toBeInTheDocument();
    expect(screen.getByText(solRel.answer.text)).toBeInTheDocument();
    const below = document.querySelector('[data-group="below"]') as HTMLElement;
    const above = document.querySelector('[data-group="above"]') as HTMLElement;
    expect(within(below).getByRole("heading", { name: "Fell further than SOL" })).toBeInTheDocument();
    expect(within(below).getByText("AAA")).toBeInTheDocument();
    expect(within(above).getByText("and 1 more")).toBeInTheDocument();
    expect(screen.getByText(/stable-value tokens excluded/)).toBeInTheDocument();
  });

  it("has a table view listing every token with its group", () => {
    render(<SolTable data={solRel} />);
    const table = screen.getByRole("table", { hidden: true });
    const body = within(table).getAllByRole("row", { hidden: true }).slice(1);
    expect(body).toHaveLength(rows.length);
    expect(body[0]).toHaveTextContent("FFF");
    expect(body[0]).toHaveTextContent("Held up better than SOL");
    expect(body.at(-1)).toHaveTextContent("Fell further than SOL");
  });
});

describe("stablecoin toggle", () => {
  it("excludes by default and submits include", () => {
    const { container } = render(<StablecoinToggle population={population} />);
    const sw = screen.getByRole("switch", { name: "Include stable-value tokens" });
    expect(sw).toHaveAttribute("aria-checked", "false");
    const input = container.querySelector('input[name="stablecoins"]') as HTMLInputElement;
    expect(input.value).toBe("include");
    expect(container.querySelector("form")).toHaveAttribute("action", "/");
    expect(screen.getByTestId("stablecoin-note")).toHaveTextContent("2 stable-value tokens excluded");
  });

  it("is on when stablecoins are included and submits exclude", () => {
    const { container } = render(<StablecoinToggle population={{ ...population, stablecoins: "include", stablecoins_excluded: 0 }} />);
    expect(screen.getByRole("switch")).toHaveAttribute("aria-checked", "true");
    expect((container.querySelector('input[name="stablecoins"]') as HTMLInputElement).value).toBe("exclude");
    expect(screen.getByTestId("stablecoin-note")).toHaveTextContent("Stable-value tokens included");
  });

  it("reads the URL parameter", () => {
    expect(stablecoinMode(undefined)).toBe("exclude");
    expect(stablecoinMode("include")).toBe("include");
    expect(stablecoinMode(["include", "exclude"])).toBe("include");
    expect(stablecoinMode("yes")).toBe("exclude");
  });
});

describe("reading cards", () => {
  it("places each takeaway on the card with its id", () => {
    render(<ReadingCards insights={section(insights)} sol={null} gainers={null} losers={null} />);
    const cards = document.querySelectorAll("article[data-card]");
    expect(cards).toHaveLength(9);
    const card = (id: string) => document.querySelector(`[data-card="${id}"]`) as HTMLElement;
    expect(card("sol_volume")).toHaveTextContent("Volume is 1.4× a usual day");
    expect(card("sol_volume").querySelector('[data-chip="analysis"]')).not.toBeNull();
    expect(card("biggest_loss")).toHaveTextContent("lost more than 10% today");
    expect(card("biggest_loss").querySelector('[data-chip="fact"]')).not.toBeNull();
    expect(card("sol_price").querySelector("[data-chip]")).toBeNull();
    expect(card("biggest_gain")).not.toHaveTextContent("lost more than");
  });

  it("shows Unavailable on every card when insights are missing", () => {
    render(<ReadingCards insights={section(null)} sol={null} gainers={null} losers={null} />);
    expect(screen.getAllByText("Market data temporarily unavailable")).toHaveLength(9);
  });

  it("bins 24h changes for the histogram", () => {
    const h = histogram([-3.5, -0.1, 0.2, 1.9, 2.1]);
    expect(h.start).toBe(-4);
    expect(h.counts).toEqual([1, 1, 2, 1]);
    expect(histogram([]).counts).toEqual([]);
  });
});

describe("question tables", () => {
  it("shows compact dollars, and a dash for zero", () => {
    render(
      <PoolsSection
        data={{
          answer: { kind: "fact", text: "Pools.", refs: [], evidence: [] },
          n: 2,
          n_new: 0,
          n_hot: 0,
          buys_led: 0,
          rows: [
            { address: "p1", name: "A / SOL", dex: "raydium", volume_24h_usd: 837_300, reserve_usd: 160_830, buys_24h: 1, sells_24h: 1, created_at: null, age_days: 30, new_pool: false, turnover: 5, thin_pool: false },
            { address: "p2", name: "B / SOL", dex: "orca", volume_24h_usd: 472_590_000, reserve_usd: 0, buys_24h: 1, sells_24h: 1, created_at: null, age_days: 30, new_pool: false, turnover: 1, thin_pool: false },
          ],
        }}
      />,
    );
    const a = screen.getByRole("link", { name: "A / SOL" }).closest("tr")!;
    expect(within(a).getByText("$837K")).toBeInTheDocument();
    expect(within(a).getByText("$161K")).toBeInTheDocument();
    const b = screen.getByRole("link", { name: "B / SOL" }).closest("tr")!;
    expect(within(b).getByText("$472.59M")).toBeInTheDocument();
    expect(within(b).getByText("—")).toBeInTheDocument();
  });
});

describe("null sections", () => {
  it("shows Unavailable for each missing tile", () => {
    render(<GlanceTiles glance={insights.glance} />);
    expect(screen.getAllByRole("status")).toHaveLength(4);
  });

  it("shows Unavailable for missing question sections and the SOL chart", () => {
    render(
      <>
        <SolSection data={null} />
        <UnusualSection data={null} />
        <MoneySection data={null} />
        <PoolsSection data={null} />
      </>,
    );
    expect(screen.getAllByText("Market data temporarily unavailable")).toHaveLength(4);
    expect(screen.getByRole("heading", { name: "Where is the money trading?" })).toBeInTheDocument();
  });

  it("flags thin markets, thin pools and new pools", () => {
    render(
      <>
        <UnusualSection
          data={{
            answer: { kind: "analysis", text: "One token traded at least twice its usual volume.", refs: [], evidence: [] },
            n: 1,
            base: 5,
            thin: 1,
            rows: [
              {
                mint: "m1",
                symbol: "TIN",
                name: "Tin",
                image_url: null,
                multiple: 3.2,
                volume_vs_median: 2.2,
                volume_24h_usd: 200_000,
                change_24h_pct: 4,
                liquidity_usd: 90_000,
                thin_market: true,
                stablecoin: null,
              },
            ],
          }}
        />
        <PoolsSection
          data={{
            answer: { kind: "fact", text: "One of the 1 opened in the last 7 days.", refs: [], evidence: [] },
            n: 1,
            n_new: 1,
            n_hot: 1,
            buys_led: 1,
            rows: [
              {
                address: "p1",
                name: "TIN / SOL",
                dex: "raydium",
                volume_24h_usd: 5_000_000,
                reserve_usd: 100_000,
                buys_24h: 30,
                sells_24h: 10,
                created_at: null,
                age_days: 2,
                new_pool: true,
                turnover: 50,
                thin_pool: true,
              },
            ],
          }}
        />
      </>,
    );
    expect(screen.getByText("Thin market")).toBeInTheDocument();
    expect(screen.getByText("Thin pool")).toBeInTheDocument();
    expect(screen.getByText("new")).toBeInTheDocument();
    expect(screen.getByText("3.2×")).toBeInTheDocument();
    expect(poolAge(0.2)).toBe("5 h");
    expect(poolAge(1)).toBe("1 day");
    expect(poolAge(90)).toBe("3 months");
  });
});
