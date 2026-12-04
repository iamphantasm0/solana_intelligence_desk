import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { CoinGeckoAttribution } from "./CoinGeckoAttribution";

describe("CoinGeckoAttribution", () => {
  it("links to CoinGecko", () => {
    render(<CoinGeckoAttribution variant="footer" />);
    const a = screen.getByRole("link", { name: "Data provided by CoinGecko" });
    expect(a).toHaveAttribute("href", "https://www.coingecko.com");
    expect(screen.queryByText(/GeckoTerminal/)).toBeNull();
  });

  it.each(["inline", "footer"] as const)("renders the CoinGecko logo in the %s variant", (variant) => {
    render(<CoinGeckoAttribution variant={variant} />);
    const img = screen.getByRole("img", { name: "CoinGecko" });
    expect(img.getAttribute("src")).toContain("coingecko-logo.svg");
    expect(img.closest("a")).toHaveAttribute("href", "https://www.coingecko.com");
  });

  it("adds the on-chain link", () => {
    render(<CoinGeckoAttribution variant="inline" onchain />);
    expect(screen.getByRole("link", { name: "On-chain data provided by GeckoTerminal" })).toHaveAttribute(
      "href",
      "https://www.geckoterminal.com",
    );
  });
});
