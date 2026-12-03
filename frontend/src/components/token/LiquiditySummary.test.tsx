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

  it("shows dashes for the base asset", () => {
    render(<LiquiditySummary liquidity={null} isBaseAsset />);
    expect(screen.getAllByText("Not meaningful for SOL, the base asset of most pools").length).toBeGreaterThan(0);
  });
});
