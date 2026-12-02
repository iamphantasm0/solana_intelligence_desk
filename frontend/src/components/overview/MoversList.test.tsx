import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { Section, TokenRow } from "@/lib/api/types";
import { MoversList } from "./MoversList";

const row = (mint: string, symbol: string): TokenRow => ({
  indicators: {},
  mint,
  symbol,
  name: `${symbol} coin`,
  market: { coingecko_id: symbol.toLowerCase(), price_usd: 1.5, change_24h_pct: 12.3 },
});

const sec = (data: TokenRow[] | null): Section<TokenRow[]> => ({
  data,
  reason: data ? null : "data_unavailable",
  as_of: "2026-12-02T10:00:00Z",
  stale: false,
});

describe("MoversList", () => {
  it("links each row to its token page", () => {
    render(<MoversList kind="gainers" section={sec([row("MintA", "AAA"), row("MintB", "BBB")])} />);
    expect(screen.getByRole("link", { name: /AAA/ })).toHaveAttribute("href", "/token/MintA");
    expect(screen.getByRole("link", { name: /BBB/ })).toHaveAttribute("href", "/token/MintB");
    expect(screen.getByText("Tokens with at least $50k on-chain liquidity")).toBeInTheDocument();
  });

  it("shows empty states", () => {
    const { rerender } = render(<MoversList kind="gainers" section={sec([])} />);
    expect(screen.getByText("No gainers right now")).toBeInTheDocument();
    rerender(<MoversList kind="losers" section={sec([])} />);
    expect(screen.getByText("No losers right now")).toBeInTheDocument();
  });

  it("shows Unavailable when data is null", () => {
    render(<MoversList kind="losers" section={sec(null)} />);
    expect(screen.getByRole("status")).toBeInTheDocument();
  });
});
