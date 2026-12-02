import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AsOfBadge } from "./AsOfBadge";

describe("AsOfBadge", () => {
  it("renders a fresh badge", () => {
    render(<AsOfBadge asOf="2026-12-02T12:04:00Z" stale={false} />);
    const el = screen.getByText("as of 12:04 UTC").parentElement!;
    expect(el).toHaveAttribute("data-stale", "false");
    expect(screen.queryByText("Stale")).toBeNull();
  });

  it("renders a visible stale state with a tooltip", () => {
    render(<AsOfBadge asOf="2026-12-02T12:04:00Z" stale />);
    expect(screen.getByText("Stale")).toBeInTheDocument();
    const el = screen.getByText("as of 12:04 UTC").parentElement!;
    expect(el).toHaveAttribute("data-stale", "true");
    expect(el.getAttribute("title")).toMatch(/older than usual/);
  });
});
