import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { LiquiditySummary } from "./LiquiditySummary";

describe("LiquiditySummary", () => {
  it("renders the share from liquidity.top_pool_share and the pool count", () => {
    render(
      <LiquiditySummary
        liquidity={{
          total_usd: 1_000_000,
          pool_count: 12,
          top_pool_share: 0.443,
          top_pool: { address: "PoolAddr", name: "JUP / SOL", dex: "orca" },
        }}
      />,
    );
    expect(screen.getByText("44.3%")).toBeInTheDocument();
    expect(screen.getByText("Total liquidity (top 12 pools)")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /JUP \/ SOL/ })).toHaveAttribute("href", "/pool/PoolAddr");
  });

  it("shows liquidity and reserves as compact dollars", () => {
    render(
      <LiquiditySummary
        liquidity={{
          total_usd: 371_081.89,
          pool_count: 20,
          top_pool_share: 0.331,
          top_pool: { address: "PoolAddr", name: "STRK / USDC", dex: "meteora", reserve_usd: 122_925.34 },
        }}
      />,
    );
    expect(screen.getByText("$371K")).toBeInTheDocument();
    expect(screen.getByText("$123K")).toBeInTheDocument();
    expect(screen.queryByText("$371,081.89")).toBeNull();
  });

  it("shows dashes for the base asset", () => {
    render(<LiquiditySummary liquidity={null} isBaseAsset />);
    expect(screen.getAllByText("Not meaningful for SOL, the base asset of most pools").length).toBeGreaterThan(0);
  });
});
