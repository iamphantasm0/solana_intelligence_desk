import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { Section, TokenRow } from "@/lib/api/types";
import { UnusualVolume } from "./UnusualVolume";

describe("UnusualVolume", () => {
  it("renders Unavailable for the pending reason", () => {
    const s: Section<TokenRow[]> = { data: null, reason: "indicators_pending", as_of: null, stale: false };
    render(<UnusualVolume section={s} />);
    expect(screen.getByRole("status")).toHaveTextContent("Indicators coming soon");
    expect(screen.queryByRole("list")).toBeNull();
  });

  it("renders a list when data is present", () => {
    const s: Section<TokenRow[]> = {
      data: [{ mint: "MintA", symbol: "AAA", name: "A coin" }],
      reason: null,
      as_of: null,
      stale: false,
    };
    render(<UnusualVolume section={s} />);
    expect(screen.getByRole("list")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /AAA/ })).toHaveAttribute("href", "/token/MintA");
  });
});
