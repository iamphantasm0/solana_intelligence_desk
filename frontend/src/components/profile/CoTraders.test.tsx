import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { CoTraderRow } from "@/lib/api/types";
import { CoTraders } from "./CoTraders";

const ADDR = "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM";
const TX = "5wKnf2JeWE6VfuzB17xwCXS98kNhg74VJYvHE9KgLQRm3b9QtHZNDh5rwRB6G2RMmvomBhu17tTjZhHFrcUVFjzk";
const row: CoTraderRow = {
  address: ADDR,
  explorer_url: `https://solscan.io/account/${ADDR}`,
  tokens: [
    { mint: "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN", symbol: "JUP" },
    { mint: "MintWithoutSymbol1111111111111111111111111", symbol: null },
    { mint: "MintThree11111111111111111111111111111111", symbol: "TRI" },
  ],
  token_count: 3,
  paired_trades: 5,
  evidence: [{ tx_hash: TX, explorer_url: `https://solscan.io/tx/${TX}` }],
};

describe("CoTraders", () => {
  it("shows the title, caveat and coverage note with each row's links", () => {
    render(<CoTraders rows={[row]} />);
    expect(screen.getByRole("heading", { name: "Seen trading alongside" })).toBeInTheDocument();
    expect(screen.getByText("Computed from CoinGecko trades SID has stored")).toBeInTheDocument();
    expect(screen.getByText(/co-timing is not common ownership/i)).toBeInTheDocument();
    expect(screen.getByText(/based on trades SID has seen; ±10 min, 3\+ tokens/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "9WzD…AWWM" })).toHaveAttribute("href", `/wallet/${ADDR}`);
    expect(screen.getByRole("link", { name: "View on Solscan" })).toHaveAttribute("href", row.explorer_url);
    expect(screen.getByRole("link", { name: "JUP" })).toHaveAttribute("href", "/token/JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN");
    expect(screen.getByRole("link", { name: "Mint…1111" }).getAttribute("href")).toBe("/token/MintWithoutSymbol1111111111111111111111111");
    expect(screen.getByText(/5 paired trades/)).toBeInTheDocument();
    const ev = screen.getByRole("link", { name: /Transaction 5wKnf2Je/ });
    expect(ev).toHaveAttribute("href", `https://solscan.io/tx/${TX}`);
  });

  it("says so when no wallet qualifies", () => {
    render(<CoTraders rows={[]} />);
    expect(screen.getByRole("status")).toHaveTextContent(
      "No wallet traded alongside this one on 3 or more tokens in the trades SID has seen.",
    );
  });

  it("shows the unavailable state instead of the empty state", () => {
    render(<CoTraders rows={[]} unavailable />);
    const status = screen.getByRole("status");
    expect(status).toHaveTextContent(/temporarily unavailable/i);
    expect(within(status).queryByText(/No wallet traded alongside/)).toBeNull();
  });

  it("never uses ownership or identity wording", () => {
    const { container } = render(<CoTraders rows={[row]} />);
    for (const w of ["whale", "insider", "bot", "sniper", "manipulator", "same owner", "linked", "connected"]) {
      expect(container.textContent?.toLowerCase()).not.toContain(w);
    }
  });
});
