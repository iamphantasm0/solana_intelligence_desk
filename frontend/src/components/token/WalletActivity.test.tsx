import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { TokenWallets } from "@/lib/api/types";
import { WalletActivityView } from "./WalletActivity";

const ADDR = "CYSsQsbx2YVi1JKiZua1PQubt7QuAFtJ9HY7xYUKGN94";

const base = (over: Partial<TokenWallets> = {}): TokenWallets => ({
  activity: {
    trade_count: 300,
    distinct_wallets: 40,
    buyer_wallets: 25,
    net_buyer_wallets: 22,
    net_seller_wallets: 15,
    total_buy_usd: 1000,
    total_sell_usd: 800,
    top5_buy_share: 0.623,
    wallets: [],
  },
  top_traders: [
    {
      address: ADDR,
      label: "Example label",
      realized_pnl_usd: 12_500,
      unrealized_pnl_usd: null,
      buys: 3,
      sells: 2,
      buy_usd: 4200,
      sell_usd: 5100,
      explorer_url: `https://solscan.io/account/${ADDR}`,
    },
    {
      address: "DkaA821Ptwfskum5Q3XfeES5TYcstaz4jqbyfwE5g3nS",
      label: null,
      realized_pnl_usd: null,
      unrealized_pnl_usd: null,
      buys: null,
      sells: null,
      buy_usd: null,
      sell_usd: null,
      explorer_url: "https://solscan.io/account/DkaA821Ptwfskum5Q3XfeES5TYcstaz4jqbyfwE5g3nS",
    },
  ],
  holders: { top10_pct: 48.3, top40_pct: 70, holders: [] },
  read: [{ kind: "analysis", text: "Five wallets made 62% of the buying in the latest 300 trades (about 9 minutes).", refs: [], evidence: [] }],
  unavailable: {},
  as_of: "2026-12-04T10:30:00Z",
  stale: false,
  ...over,
});

describe("WalletActivityView", () => {
  it("shows the read, the figures and the traders table", () => {
    render(<WalletActivityView data={base()} />);
    expect(screen.getByText(/Five wallets made 62% of the buying/)).toBeInTheDocument();
    expect(screen.getByText("40")).toBeInTheDocument();
    expect(screen.getByText("22 vs 15")).toBeInTheDocument();
    expect(screen.getByText("62.3%")).toBeInTheDocument();
    expect(screen.getByText("48.3%")).toBeInTheDocument();
    const link = screen.getByRole("link", { name: "CYSs…GN94" });
    expect(link).toHaveAttribute("href", `/wallet/${ADDR}`);
    expect(screen.getByRole("link", { name: "CYSs…GN94 on Solscan" })).toHaveAttribute(
      "href",
      `https://solscan.io/account/${ADDR}`,
    );
    expect(screen.getByRole("columnheader", { name: "Realized PnL (CoinGecko)" })).toBeInTheDocument();
    expect(screen.getByText("$12.5K")).toBeInTheDocument();
  });

  it("renders the CoinGecko label chip only when a label is present", () => {
    render(<WalletActivityView data={base()} />);
    expect(screen.getAllByText(/CoinGecko label:/)).toHaveLength(1);
    expect(screen.getByText("CoinGecko label: Example label")).toBeInTheDocument();
  });

  it("says so when there is nothing to show", () => {
    render(<WalletActivityView data={base({ activity: null, top_traders: [], holders: null, read: [] })} />);
    expect(screen.getByText("No wallet activity found for this token yet.")).toBeInTheDocument();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("explains a token CoinGecko has no top traders for, and keeps the rest", () => {
    render(
      <WalletActivityView
        data={base({ top_traders: [], unavailable: { top_traders: "not_supported_for_token" } })}
      />,
    );
    expect(screen.getByText(/does not provide top traders for this token/)).toBeInTheDocument();
    expect(screen.queryByText(/Temporarily unavailable from CoinGecko/)).toBeNull();
    expect(screen.getByText("22 vs 15")).toBeInTheDocument();
  });

  it("names the parts that are temporarily unavailable", () => {
    render(<WalletActivityView data={base({ holders: null, unavailable: { holders: "data_unavailable" } })} />);
    expect(screen.getByText(/Temporarily unavailable from CoinGecko: holders\./)).toBeInTheDocument();
  });

  it("marks stale data", () => {
    render(<WalletActivityView data={base({ stale: true })} />);
    const status = screen.getByText(/shows the last data it returned/);
    expect(status).toBeInTheDocument();
    expect(within(document.body).getByText("Stale")).toBeInTheDocument();
  });

  it("links to the CoinGecko attribution", () => {
    render(<WalletActivityView data={base()} />);
    expect(screen.getAllByRole("link", { name: /CoinGecko/i }).length).toBeGreaterThan(0);
  });
});
