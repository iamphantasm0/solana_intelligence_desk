import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { Metric, TokenDetail } from "@/lib/api/types";
import { IndicatorsPanel } from "./IndicatorsPanel";

const full: Record<string, Metric> = {
  volume_vs_median: { value: 2, source: "coingecko_aggregate" },
  dex_volume_to_liquidity: { value: 1.2345, source: "onchain" },
  top_pool_share: { value: 0.625, source: "onchain" },
  buy_sell_ratio: { value: 0.5, source: "onchain" },
};

function row(name: string): HTMLElement {
  return screen.getByRole("article", { name });
}

describe("IndicatorsPanel", () => {
  it("formats each value", () => {
    render(<IndicatorsPanel indicators={full} />);
    expect(within(row("Volume vs median")).getByText("+200% vs 7-day median")).toBeInTheDocument();
    expect(within(row("DEX volume to liquidity")).getByText("1.23")).toBeInTheDocument();
    expect(within(row("Top pool share")).getAllByText("62.5%").length).toBeGreaterThan(0);
    expect(within(row("Buy to sell ratio")).getByText("0.50")).toBeInTheDocument();
    expect(document.querySelectorAll('[data-chip="analysis"]')).toHaveLength(4);
  });

  it("shows the plain-language reason for a null value", () => {
    render(
      <IndicatorsPanel
        indicators={{
          ...full,
          volume_vs_median: { value: null, reason: "insufficient_history", source: "coingecko_aggregate" },
          buy_sell_ratio: { value: null, reason: "not_meaningful_for_base_asset", source: "onchain" },
        }}
      />,
    );
    const vm = row("Volume vs median");
    expect(within(vm).getByText("Not enough history yet (needs 3+ days)")).toBeInTheDocument();
    expect(within(vm).queryByText(/vs 7-day median/)).toBeNull();
    expect(within(row("Buy to sell ratio")).getByText(/Not meaningful for SOL/)).toBeInTheDocument();
  });

  it("labels the volume source", () => {
    const { rerender } = render(<IndicatorsPanel indicators={full} />);
    expect(within(row("Volume vs median")).getByText("CoinGecko aggregate volume, all markets")).toBeInTheDocument();
    expect(within(row("Top pool share")).getByText("On-chain, all pools")).toBeInTheDocument();
    rerender(
      <IndicatorsPanel
        indicators={{ ...full, volume_vs_median: { value: 1, source: "onchain_top_pool" } }}
      />,
    );
    expect(within(row("Volume vs median")).getByText("On-chain volume, top DEX pool")).toBeInTheDocument();
  });

  it("links every indicator to its methodology section", () => {
    render(<IndicatorsPanel indicators={full} />);
    for (const id of ["volume_vs_median", "dex_volume_to_liquidity", "top_pool_share", "buy_sell_ratio"]) {
      const link = document.querySelector(`a[href="/methodology#${id}"]`);
      expect(link).not.toBeNull();
    }
  });

  it("quotes the backend's top pool share of DEX volume, the figure the read uses", () => {
    const detail = {
      onchain: { volume_24h_usd: 12_640_000 },
      liquidity: { total_usd: 371_081.89, pool_count: 20, top_pool_share: 0.331, top_pool: { address: "p", name: "STRK / USDC", dex: "meteora", volume_24h_usd: 5_010_000 } },
      context: { tracked: false, top_pool_volume_share: 0.4 },
    } as Partial<TokenDetail>;
    render(<IndicatorsPanel indicators={full} detail={detail} />);
    const card = row("Top pool share");
    expect(card).toHaveTextContent("STRK / USDC on Meteora holds the largest slice of liquidity and 40.0% of DEX volume.");
  });

  it("falls back to the top pool over all DEX volume without a backend share", () => {
    const detail = {
      onchain: { volume_24h_usd: 12_640_000 },
      liquidity: { total_usd: 371_081.89, pool_count: 20, top_pool_share: 0.331, top_pool: { address: "p", name: "STRK / USDC", dex: "meteora", volume_24h_usd: 5_010_000 } },
    } as Partial<TokenDetail>;
    render(<IndicatorsPanel indicators={full} detail={detail} />);
    expect(row("Top pool share")).toHaveTextContent("and 39.6% of DEX volume.");
  });

  it("shows liquidity and volume as compact dollars", () => {
    const detail = {
      market: { coingecko_id: "x", volume_24h_usd: 1_359_000 },
      onchain: { volume_24h_usd: 452_100 },
      liquidity: { total_usd: 371_081.89, pool_count: 20, top_pool_share: 0.331 },
    } as Partial<TokenDetail>;
    render(<IndicatorsPanel indicators={{ ...full, volume_vs_median: { value: 0.5, source: "coingecko_aggregate" } }} detail={detail} />);
    // $1,359,000 over 1.5 gives a $906,000 median day
    expect(row("Volume vs median")).toHaveTextContent("$1.36M in the last 24h against a $906K median day.");
    const dex = row("DEX volume to liquidity");
    expect(within(dex).getByText("$452K")).toBeInTheDocument();
    expect(within(dex).getByText("$371K")).toBeInTheDocument();
    expect(dex).not.toHaveTextContent("$371,081.89");
  });

  it("copes with an empty indicators object", () => {
    render(<IndicatorsPanel indicators={{}} />);
    expect(screen.getAllByText("Market data temporarily unavailable").length).toBeGreaterThan(0);
  });
});
