import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { DepthRow, TokenDepth } from "@/lib/api/types";
import { formatQuotedAt, LiquidityDepth, LiquidityDepthView, parseCustomUsd, sizeLabel } from "./LiquidityDepth";

const QUOTED = "2026-12-04T10:30:09Z";

const okRow = (size_usd: number, amm: number, route: number, hops = 2): DepthRow => ({
  size_usd,
  amm: { status: "ok", output_usd: size_usd * (1 - amm / 100), cost_pct: amm },
  route: { status: "ok", output_usd: size_usd * (1 - route / 100), cost_pct: route, hops, quoted_at: QUOTED },
  difference_pts: 1.2,
});

const base = (over: Partial<TokenDepth> = {}): TokenDepth => ({
  sizes_usd: [100, 1000, 10000, 50000],
  quote_asset: "USDC",
  rows: [okRow(100, 0.2, 0.3), okRow(1000, 1.5, 0.5), okRow(10000, 12.6, 4.1, 3), okRow(50000, 40, 9)],
  pool: { address: "P", dex: "pumpswap", model: "constant_product", fee: 0.003, fee_source: "estimated_third_party" },
  read: [
    { kind: "fact", text: "Selling $10K at once through the PumpSwap pool alone would cost about 12.6%, including its 0.30% fee.", refs: [], evidence: [] },
    { kind: "analysis", text: "Jupiter's quote, which can route across venues, implies a cost of about 4.1%.", refs: [], evidence: [] },
  ],
  quoted_at: QUOTED,
  as_of: "2026-12-04T10:30:00Z",
  stale: false,
  ...over,
});

const withRows = (rows: DepthRow[], over: Partial<TokenDepth> = {}) => base({ rows, ...over });

describe("LiquidityDepthView", () => {
  it("shows the read, labels, quoted time, fee and the table", () => {
    render(<LiquidityDepthView data={base()} />);
    expect(screen.getByRole("heading", { name: "What would selling it return?" })).toBeInTheDocument();
    expect(screen.getByText(/Selling \$10K at once through the PumpSwap pool alone would cost about 12.6%/)).toBeInTheDocument();
    expect(screen.getByText("Quoted at 10:30:09 UTC")).toBeInTheDocument();
    expect(screen.getByText(/Quote by Jupiter: an estimate, not a guaranteed fill/)).toBeInTheDocument();
    expect(screen.getByText(/Model: constant-product pool \(PumpSwap, fee 0\.30%, estimated\)/)).toBeInTheDocument();
    const table = screen.getByRole("table", { name: /all-in cost of selling standard sizes/i });
    expect(within(table).getAllByRole("row")).toHaveLength(5);
    expect(within(table).getByText("3 hops")).toBeInTheDocument();
    expect(within(table).getByRole("columnheader", { name: /Model: all-in cost, including fees/ })).toHaveTextContent(
      "fee 0.30%, estimated",
    );
    expect(within(table).getByRole("columnheader", { name: /Jupiter quote: all-in cost, including fees/ })).toBeInTheDocument();
    expect(within(table).getAllByText("+1.2 pts")).toHaveLength(4);
    expect(within(table).getByText("$10K")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /All-in cost against sell size/ })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Powered by CoinGecko" })).toBeInTheDocument();
  });

  it("leads with the pool model on CoinGecko reserves, with Jupiter's quote as a cross-check", () => {
    render(<LiquidityDepthView data={base()} />);
    const figs = screen.getByTestId("exit-figures");
    expect(within(figs).getByText(/Selling \$1K at once returns about/)).toBeInTheDocument();
    expect(within(figs).getByText("$985")).toBeInTheDocument();
    expect(within(figs).getByText(/Selling \$10K at once returns about/)).toBeInTheDocument();
    expect(within(figs).getByText("$8,740")).toBeInTheDocument();
    expect(within(figs).getByText("12.6%")).toBeInTheDocument();
    expect(within(figs).getAllByText(/exit cost · pool model on CoinGecko reserves/)).toHaveLength(2);
    const checks = within(figs).getAllByTestId("exit-check");
    expect(checks).toHaveLength(2);
    expect(checks[1]).toHaveTextContent("Jupiter quote, which can route across venues: $9,590 (4.1%)");
  });

  it("falls back to Jupiter's quote, saying why, when the pool can't be modelled; nothing when neither has a number", () => {
    const unsupported = (s: number, route: number): DepthRow => ({
      ...okRow(s, 0, route),
      amm: { status: "unsupported_pool_model", output_usd: null, cost_pct: null },
      difference_pts: null,
    });
    const { unmount } = render(
      <LiquidityDepthView data={withRows([unsupported(1000, 0.5)], { pool: { address: "P", dex: "orca", model: "unsupported" } })} />,
    );
    const figs = screen.getByTestId("exit-figures");
    expect(within(figs).getByText(/exit cost · Jupiter quote \(pool type not modelled\)/)).toBeInTheDocument();
    expect(within(figs).queryByTestId("exit-check")).toBeNull();
    unmount();
    const none: DepthRow = {
      ...unsupported(1000, 0),
      route: { status: "no_route", output_usd: null, cost_pct: null, hops: null, quoted_at: null },
    };
    render(<LiquidityDepthView data={withRows([none])} />);
    expect(screen.queryByTestId("exit-figures")).toBeNull();
  });

  it("shows the pool model without a cross-check when Jupiter has no number", () => {
    const row: DepthRow = {
      ...okRow(1000, 1.5, 0),
      route: { status: "unavailable", output_usd: null, cost_pct: null, hops: null, quoted_at: null },
      difference_pts: null,
    };
    render(<LiquidityDepthView data={withRows([row])} />);
    const figs = screen.getByTestId("exit-figures");
    expect(within(figs).getByText(/pool model on CoinGecko reserves/)).toBeInTheDocument();
    expect(within(figs).queryByTestId("exit-check")).toBeNull();
  });

  it("ends the cost footnote without a stray space before the full stop", () => {
    const { container } = render(<LiquidityDepthView data={base()} />);
    const text = container.textContent ?? "";
    expect(text).toContain("fees included.");
    expect(text).not.toMatch(/included\s+\./);
  });

  it("never uses position or trading wording", () => {
    const { container } = render(<LiquidityDepthView data={base()} />);
    expect(container.textContent).not.toMatch(/your position|swap|trade now|buy|execute/i);
    expect(container.querySelector("button, a[href*='jup.ag']")).toBeNull();
  });

  it("shows unsupported_pool_model without any number for the model", () => {
    const rows = [100, 1000].map((s) => ({
      ...okRow(s, 1, 1),
      amm: { status: "unsupported_pool_model" as const, output_usd: null, cost_pct: null },
      difference_pts: null,
    }));
    render(<LiquidityDepthView data={withRows(rows, { pool: { address: "P", dex: "orca", model: "unsupported" } })} />);
    expect(screen.getAllByText("Pool type not modelled")).toHaveLength(2);
    expect(screen.getByText(/^Model: not available for this token./)).toBeInTheDocument();
  });

  it("shows no_reserves", () => {
    const rows = [100, 1000].map((s) => ({
      ...okRow(s, 1, 1),
      amm: { status: "no_reserves" as const, output_usd: null, cost_pct: null },
      difference_pts: null,
    }));
    render(<LiquidityDepthView data={withRows(rows)} />);
    expect(screen.getAllByText("No reserve data")).toHaveLength(2);
  });

  it("shows no_route", () => {
    const rows = [100, 1000].map((s) => ({
      ...okRow(s, 1, 1),
      route: { status: "no_route" as const, output_usd: null, cost_pct: null, hops: null, quoted_at: null },
      difference_pts: null,
    }));
    render(<LiquidityDepthView data={withRows(rows, { quoted_at: null })} />);
    expect(screen.getAllByText("No route found")).toHaveLength(2);
    expect(screen.getByText("Jupiter found no route for these sizes.")).toBeInTheDocument();
    expect(screen.getByText("Quoted at —")).toBeInTheDocument();
  });

  it("shows unavailable", () => {
    const rows = [100, 1000].map((s) => ({
      ...okRow(s, 1, 1),
      route: { status: "unavailable" as const, output_usd: null, cost_pct: null, hops: null, quoted_at: null },
      difference_pts: null,
    }));
    render(<LiquidityDepthView data={withRows(rows, { quoted_at: null })} />);
    expect(screen.getAllByText("Quote unavailable")).toHaveLength(2);
    expect(screen.getByText("Jupiter quotes are unavailable at the moment.")).toBeInTheDocument();
  });

  it("flags a stale quote with its original time", () => {
    const rows = [okRow(100, 1, 1), okRow(1000, 2, 2)].map((r) => ({
      ...r,
      route: { ...r.route, status: "stale" as const, quoted_at: "2026-12-04T10:25:01Z" },
    }));
    render(<LiquidityDepthView data={withRows(rows, { stale: true })} />);
    expect(screen.getAllByText("Stale, quoted 10:25:01 UTC")).toHaveLength(2);
    expect(screen.getByText(/Jupiter is slow to respond/)).toBeInTheDocument();
  });

  it("says so when neither method has a number", () => {
    const rows = [100, 1000].map((s) => ({
      ...okRow(s, 1, 1),
      amm: { status: "unsupported_pool_model" as const, output_usd: null, cost_pct: null },
      route: { status: "unavailable" as const, output_usd: null, cost_pct: null, hops: null, quoted_at: null },
      difference_pts: null,
    }));
    render(<LiquidityDepthView data={withRows(rows, { read: [], pool: null, quoted_at: null })} />);
    expect(screen.getByText("No depth estimate is available for this token right now.")).toBeInTheDocument();
  });
});

describe("helpers", () => {
  it("formats sizes and times", () => {
    expect(sizeLabel(100)).toBe("$100");
    expect(sizeLabel(50000)).toBe("$50K");
    expect(sizeLabel(2500)).toBe("$2.5K");
    expect(sizeLabel(1_000_000)).toBe("$1M");
    expect(formatQuotedAt(null)).toBe("—");
  });
  it("parses the custom size within the API bounds", () => {
    expect(parseCustomUsd("25,000")).toBe(25000);
    expect(parseCustomUsd("$10")).toBe(10);
    expect(parseCustomUsd("9")).toBeNull();
    expect(parseCustomUsd("1000001")).toBeNull();
    expect(parseCustomUsd("12.5")).toBeNull();
    expect(parseCustomUsd("abc")).toBeNull();
  });
});

describe("LiquidityDepth (container)", () => {
  afterEach(() => vi.restoreAllMocks());

  function renderWith(fetchMock: (input: string) => Promise<Response>) {
    vi.stubGlobal("fetch", fetchMock);
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(
      <QueryClientProvider client={qc}>
        <LiquidityDepth mint="MintMint1111111111111111111111111111111111" />
      </QueryClientProvider>,
    );
  }
  const json = (body: unknown) => Promise.resolve(new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } }));

  it("loads the depth and requests a debounced custom size", async () => {
    const fetchMock = vi.fn<(input: string) => Promise<Response>>(() => json(base()));
    renderWith(fetchMock);
    expect(await screen.findByText("Quoted at 10:30:09 UTC")).toBeInTheDocument();
    expect(String(fetchMock.mock.calls[0][0])).toMatch(/\/depth$/);
    const input = screen.getByLabelText(/Add a size to compare/);
    await userEvent.type(input, "2500");
    await vi.waitFor(() => expect(fetchMock.mock.calls.some((c) => String(c[0]).endsWith("/depth?usd=2500"))).toBe(true), { timeout: 3000 });
    // One request for the final value only, not one per keystroke.
    expect(fetchMock.mock.calls.filter((c) => /usd=/.test(String(c[0])))).toHaveLength(1);
  });

  it("explains an out-of-range custom size and does not request it", async () => {
    const fetchMock = vi.fn<(input: string) => Promise<Response>>(() => json(base()));
    renderWith(fetchMock);
    await screen.findByText("Quoted at 10:30:09 UTC");
    await userEvent.type(screen.getByLabelText(/Add a size to compare/), "5");
    expect(screen.getByRole("alert")).toHaveTextContent("from 10 to 1,000,000");
    await new Promise((r) => setTimeout(r, 800));
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("shows a message when the request fails", async () => {
    renderWith(vi.fn<(input: string) => Promise<Response>>(() => Promise.resolve(new Response("{}", { status: 500 }))));
    expect(await screen.findByText("Depth data is temporarily unavailable.")).toBeInTheDocument();
  });
});
