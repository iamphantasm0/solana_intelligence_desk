import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { CoinGeckoAttribution } from "./CoinGeckoAttribution";

describe("CoinGeckoAttribution", () => {
  it("links to CoinGecko", () => {
    render(<CoinGeckoAttribution variant="footer" />);
    const a = screen.getByRole("link", { name: "Data provided by CoinGecko" });
    expect(a).toHaveAttribute("href", "https://www.coingecko.com/en/api");
    expect(screen.queryByText(/GeckoTerminal/)).toBeNull();
  });

  it("adds the on-chain line", () => {
    render(<CoinGeckoAttribution variant="inline" onchain />);
    expect(
      screen.getByText("On-chain data via GeckoTerminal (CoinGecko API)"),
    ).toBeInTheDocument();
  });
});
