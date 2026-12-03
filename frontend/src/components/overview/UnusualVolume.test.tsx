import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { Section, TokenRow } from "@/lib/api/types";
import { UnusualVolume } from "./UnusualVolume";

describe("UnusualVolume", () => {
  it("renders Unavailable for the pending reason", () => {
    const s: Section<TokenRow[]> = { data: null, reason: "indicators_pending", as_of: null, stale: false };
    render(<UnusualVolume section={s} />);
    expect(screen.getByRole("status")).toHaveTextContent("Indicators coming soon");
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("renders the multiple vs median and 24h volume, linking to the token", () => {
    const s: Section<TokenRow[]> = {
      data: [
        {
          mint: "MintA",
          symbol: "AAA",
          name: "A coin",
          market: { coingecko_id: "a", volume_24h_usd: 3_000_000 },
          indicators: { volume_vs_median: { value: 2, source: "coingecko_aggregate" } },
        },
      ],
      reason: null,
      as_of: null,
      stale: false,
    };
    render(<UnusualVolume section={s} />);
    expect(screen.getByText("+200% vs 7-day median")).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "$3.00M" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /AAA/ })).toHaveAttribute("href", "/token/MintA");
  });

  it("says so when nothing is unusual", () => {
    const s: Section<TokenRow[]> = { data: [], reason: null, as_of: null, stale: false };
    render(<UnusualVolume section={s} />);
    expect(screen.getByText("No unusual volume right now")).toBeInTheDocument();
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("renders a table when data is present", () => {
    const s: Section<TokenRow[]> = {
      data: [{ mint: "MintA", symbol: "AAA", name: "A coin", indicators: {} }],
      reason: null,
      as_of: null,
      stale: false,
    };
    render(<UnusualVolume section={s} />);
    expect(screen.getByRole("table")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /AAA/ })).toHaveAttribute("href", "/token/MintA");
  });
});
