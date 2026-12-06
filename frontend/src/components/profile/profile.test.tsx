import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { WalletProfile, WalletTag } from "@/lib/api/types";
import { CoverageNote } from "./CoverageNote";
import { ProfileTags } from "./ProfileTags";
import { TokenActivityTable } from "./TokenActivityTable";

const MINT = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN";
const tag: WalletTag = {
  tag: "accumulator",
  window: "7d",
  evidence_count: 12,
  evidence: ["5wKnf2JeWE6VfuzB17xwCXS98kNhg74VJYvHE9KgLQRm3b9QtHZNDh5rwRB6G2RMmvomBhu17tTjZhHFrcUVFjzk"],
  subject_mint: MINT,
  subject_symbol: "JUP",
};

describe("ProfileTags", () => {
  it("shows the evidence count and links each transaction to Solscan", () => {
    render(<ProfileTags tags={[tag]} />);
    expect(screen.getByTestId("wallet-tag")).toHaveTextContent("Accumulator");
    expect(screen.getByText(/12 trades/)).toBeInTheDocument();
    expect(screen.getByText(/Showing the 1 most recent of 12/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Transaction 5wKnf2Je/ })).toHaveAttribute(
      "href",
      expect.stringMatching(/^https:\/\/solscan\.io\/tx\/5wKnf2Je/),
    );
  });

  it("says so when no tag applies", () => {
    render(<ProfileTags tags={[]} />);
    expect(screen.getByRole("status")).toHaveTextContent("No behaviour tags apply");
  });
});

describe("TokenActivityTable", () => {
  const rows = [{ mint: MINT, symbol: "JUP", trades: 4, buy_usd: 2400, sell_usd: 0, net_usd: 2400 }];

  it("links tokens to their page and labels PnL as CoinGecko's", () => {
    const pnl = {
      total_realized_usd: 1,
      total_unrealized_usd: 2,
      tokens: [{ mint: MINT, realized_pnl_usd: 500 }],
    };
    render(<TokenActivityTable rows={rows} pnl={pnl} />);
    expect(screen.getByRole("link", { name: "JUP" })).toHaveAttribute("href", `/token/${MINT}`);
    expect(screen.getByRole("columnheader", { name: "Realized PnL (CoinGecko)" })).toBeInTheDocument();
    expect(within(screen.getByRole("table")).getByText("$500.00")).toBeInTheDocument();
  });

  it("drops the PnL column when PnL is unavailable", () => {
    render(<TokenActivityTable rows={rows} pnl={null} />);
    expect(screen.queryByRole("columnheader", { name: /PnL/ })).not.toBeInTheDocument();
  });
});

describe("CoverageNote", () => {
  const profile = {
    coverage: { window: "7d", trades_seen: 100, source: "coingecko_wallet_trades", truncated: true, note: "Truncated to the latest 100 trades." },
    pnl: null,
    unavailable: { pnl: "data_unavailable" },
  } as unknown as WalletProfile;

  it("shows the coverage note and the PnL-unavailable state", () => {
    render(<CoverageNote profile={profile} />);
    expect(screen.getByText("Truncated to the latest 100 trades.")).toBeInTheDocument();
    expect(screen.getByText(/PnL figures are temporarily unavailable/)).toBeInTheDocument();
  });

  it("explains implausible PnL values", () => {
    const p = { ...profile, unavailable: { pnl: "implausible_values" } } as unknown as WalletProfile;
    render(<CoverageNote profile={p} />);
    expect(screen.getByText(/implausibly large \(over \$1B\)/)).toBeInTheDocument();
    expect(screen.getByText(/program or pooled account/)).toBeInTheDocument();
    expect(screen.queryByText(/temporarily unavailable/)).not.toBeInTheDocument();
  });
});
