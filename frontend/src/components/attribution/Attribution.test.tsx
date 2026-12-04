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

  it.each(["inline", "footer"] as const)(
    "renders the CoinGecko logo inside the single CoinGecko link in the %s variant",
    (variant) => {
      const { container } = render(<CoinGeckoAttribution variant={variant} />);
      const img = container.querySelector("img")!;
      expect(img.getAttribute("src")).toContain("coingecko-logo.svg");
      expect(img).toHaveAttribute("alt", "");
      expect(img.closest("a")).toHaveAttribute("href", "https://www.coingecko.com");
      // One link, not two: the logo and the text must not be separate tab stops.
      expect(container.querySelectorAll('a[href="https://www.coingecko.com"]')).toHaveLength(1);
    },
  );

  it("adds the on-chain link", () => {
    render(<CoinGeckoAttribution variant="inline" onchain />);
    expect(screen.getByRole("link", { name: "On-chain data provided by GeckoTerminal" })).toHaveAttribute(
      "href",
      "https://www.geckoterminal.com",
    );
  });
});
