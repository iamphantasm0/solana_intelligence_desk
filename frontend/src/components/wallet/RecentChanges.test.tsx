import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { RecentChanges, formatAgo } from "./RecentChanges";

const MINT = "AKnL4NNf3DGWZJS6cPknBuEGnVsV4A4m5tgebLHaRSZ9";

function renderIt() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <RecentChanges />
    </QueryClientProvider>,
  );
}

function reply(res: Response | Promise<Response>) {
  vi.stubGlobal("fetch", vi.fn(async () => res));
}

afterEach(() => vi.unstubAllGlobals());

describe("RecentChanges", () => {
  it("shows a loading state first", () => {
    vi.stubGlobal("fetch", vi.fn(() => new Promise(() => {})));
    renderIt();
    expect(screen.getByText(/Loading recent changes/)).toBeInTheDocument();
  });

  it("shows the empty state", async () => {
    reply(Response.json({ items: [], window_days: 7 }));
    renderIt();
    expect(
      await screen.findByText("No changes in the last 7 days among the tokens alerts cover."),
    ).toBeInTheDocument();
    expect(screen.getByText(/Alerts cover tokens SID refreshes on a schedule/)).toBeInTheDocument();
    expect(screen.getByText(/a few days of volume history and about a day of liquidity history/)).toBeInTheDocument();
  });

  it("shows an error state", async () => {
    reply(Response.json({ error: "x" }, { status: 500 }));
    renderIt();
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't load recent changes");
  });

  it("lists the sentence, a token link and a time", async () => {
    reply(
      Response.json({
        window_days: 7,
        items: [
          {
            id: 1,
            kind: "alert.volume_surge",
            mint: MINT,
            symbol: "JUP",
            name: "Jupiter",
            observed_at: new Date(Date.now() - 3 * 3600_000).toISOString(),
            sentence: "Trading volume reached 3.4× its usual daily level (14:12 UTC).",
            evidence: {},
          },
        ],
      }),
    );
    renderIt();
    expect(await screen.findByText(/Trading volume reached 3.4×/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "JUP" })).toHaveAttribute("href", `/token/${MINT}`);
    expect(screen.getByText("3 h ago")).toBeInTheDocument();
    expect(screen.getByText(/Alerts cover tokens SID refreshes on a schedule/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Data provided by CoinGecko" })).toBeInTheDocument();
  });
});

describe("formatAgo", () => {
  const now = Date.parse("2026-12-04T12:00:00Z");
  it("uses minutes, hours and days", () => {
    expect(formatAgo("2026-12-04T11:59:40Z", now)).toBe("just now");
    expect(formatAgo("2026-12-04T11:30:00Z", now)).toBe("30 min ago");
    expect(formatAgo("2026-12-04T09:00:00Z", now)).toBe("3 h ago");
    expect(formatAgo("2026-12-01T12:00:00Z", now)).toBe("3 d ago");
  });
});
