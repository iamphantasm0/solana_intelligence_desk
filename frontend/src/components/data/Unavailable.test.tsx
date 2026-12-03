import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Unavailable } from "./Unavailable";

describe("Unavailable", () => {
  it.each([
    ["data_unavailable", "Market data temporarily unavailable"],
    ["indicators_pending", "Indicators coming soon"],
    ["not_listed_on_coingecko", "Not listed on CoinGecko"],
  ])("maps %s", (reason, text) => {
    render(<Unavailable reason={reason} />);
    expect(screen.getByText(text)).toBeInTheDocument();
    expect(screen.queryByText(/Last updated/)).toBeNull();
  });

  it("falls back to data_unavailable for unknown reasons", () => {
    render(<Unavailable reason="weird" />);
    expect(screen.getByText("Market data temporarily unavailable")).toBeInTheDocument();
  });

  it("shows last updated", () => {
    const iso = new Date(Date.now() - 5 * 60_000).toISOString();
    render(<Unavailable reason="data_unavailable" lastUpdated={iso} />);
    expect(screen.getByText("Last updated 5 min ago")).toBeInTheDocument();
  });
});
