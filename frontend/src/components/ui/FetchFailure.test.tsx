import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { FetchFailure } from "./FetchFailure";

describe("FetchFailure", () => {
  it("explains a 429 and links back to the same page", () => {
    render(<FetchFailure status={429} subject="wallet" href="/wallet/abc" />);
    expect(screen.getByText("Too many pages at once")).toBeInTheDocument();
    expect(screen.getByText(/opened a lot of pages in the last minute/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Try again" })).toHaveAttribute("href", "/wallet/abc");
  });

  it.each([
    [503, "wallet", "Wallet data unavailable right now", "this wallet's data"],
    [500, "token", "Token data unavailable right now", "this token's data"],
    [502, "pool", "Pool data unavailable right now", "this pool's data"],
  ] as const)("shows an honest upstream message for %s %s", (status, subject, title, frag) => {
    render(<FetchFailure status={status} subject={subject} href="/x" />);
    expect(screen.getByText(title)).toBeInTheDocument();
    expect(screen.getByText(new RegExp(frag))).toBeInTheDocument();
    expect(screen.queryByText("Market data temporarily unavailable")).toBeNull();
    expect(screen.getByRole("link", { name: "Try again" })).toHaveAttribute("href", "/x");
  });
});
