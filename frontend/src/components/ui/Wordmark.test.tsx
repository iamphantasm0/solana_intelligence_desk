import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Wordmark } from "./Wordmark";

describe("Wordmark", () => {
  it("renders the SID mark as a decorative image next to the live text, linking home", () => {
    render(<Wordmark />);
    const mark = screen.getByTestId("sid-mark");
    expect(mark).toHaveAttribute("src", "/brand/sid/sid-mark.svg");
    expect(mark).toHaveAttribute("alt", "");
    expect(mark).toHaveAttribute("aria-hidden", "true");
    expect(screen.getByRole("link", { name: "Solana Intelligence Desk, home" })).toHaveAttribute("href", "/");
    expect(screen.getByText("Solana Intelligence Desk")).toBeInTheDocument();
  });
});
