import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { PoolRow, TokenDetail } from "@/lib/api/types";
import { DEFAULT_RANGE, parseRange, rangeSearch, rangeToDays } from "@/lib/chart-range";
import { PoolsTable } from "./PoolsTable";
import { RangeTabsView } from "./RangeTabs";
import { TheRead } from "./TheRead";
import { TokenHeader } from "./TokenHeader";

// The watch star needs a QueryClient and a session; it has its own tests.
vi.mock("@/components/wallet/WatchButton", () => ({ WatchButton: () => null }));

const detail = (notices: string[]): TokenDetail => ({
  meta: { mint: "F48FcVZSX7yj17mN8ig4GQKY6gM4QK3gzRgxTrTegam4", symbol: "Warren", name: "Warren Currency", categories: ["Meme"] },
  indicators: {},
  links: {},
  notices,
  stale: false,
  as_of: "2026-12-02T10:00:00Z",
});

describe("range mapping", () => {
  it("maps tabs to API days", () => {
    expect([1, 7, 30, 90, 365]).toEqual((["1D", "7D", "30D", "90D", "1Y"] as const).map(rangeToDays));
  });
  it("parses and falls back", () => {
    expect(parseRange("30d")).toBe("30D");
    expect(parseRange("bogus")).toBe(DEFAULT_RANGE);
    expect(parseRange(null)).toBe(DEFAULT_RANGE);
  });
  it("writes the URL param, omitting the default", () => {
    expect(rangeSearch("", "90D")).toBe("?range=90D");
    expect(rangeSearch("range=90D&x=1", "7D")).toBe("?x=1");
  });
  it("tabs report the clicked range", () => {
    const onChange = vi.fn();
    render(<RangeTabsView value="7D" onChange={onChange} />);
    expect(screen.getByRole("tab", { name: "7D" })).toHaveAttribute("aria-selected", "true");
    fireEvent.click(screen.getByRole("tab", { name: "1Y" }));
    expect(onChange).toHaveBeenCalledWith("1Y");
  });
});

describe("PoolsTable", () => {
  it("shows the empty state", () => {
    render(<PoolsTable pools={[]} />);
    expect(screen.getByText("No pools found for this token")).toBeInTheDocument();
  });
  it("explains hidden pools for SOL", () => {
    render(<PoolsTable pools={[]} isBaseAsset />);
    expect(screen.getByText(/Pools are hidden for SOL/)).toBeInTheDocument();
  });
  it("links rows to the pool page", () => {
    const pool: PoolRow = { address: "PoolAddr1", name: "A / B", dex: "raydium" };
    render(<PoolsTable pools={[pool]} />);
    expect(screen.getByRole("link", { name: "A / B" })).toHaveAttribute("href", "/pool/PoolAddr1");
    expect(screen.getByText("Raydium")).toBeInTheDocument(); // display name, not the dex id
  });
});

describe("TokenHeader", () => {
  it("renders notices as a visible callout", () => {
    render(<TokenHeader detail={detail(["Market-cap data not available from CoinGecko"])} />);
    expect(screen.getByRole("note")).toHaveTextContent("Market-cap data not available from CoinGecko");
  });
  it("omits the callout without notices and shows categories", () => {
    render(<TokenHeader detail={detail([])} />);
    expect(screen.queryByRole("note")).toBeNull();
    expect(screen.getByText("Meme")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Copy mint address" })).toBeInTheDocument();
  });
});

describe("TokenHeader categories", () => {
  const many = Array.from({ length: 25 }, (_, i) => `Category ${i + 1}`);
  const withCategories = (categories: string[]): TokenDetail => {
    const d = detail([]);
    return { ...d, meta: { ...d.meta, categories } };
  };

  it("shows the first five chips and a toggle for the rest", () => {
    render(<TokenHeader detail={withCategories(many)} />);
    const list = screen.getByRole("list", { name: "Categories" });
    expect(list.querySelectorAll("li")).toHaveLength(5);
    expect(screen.getByText("Category 5")).toBeInTheDocument();
    expect(screen.queryByText("Category 6")).toBeNull();
    const toggle = screen.getByRole("button", { name: "+20 more" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(toggle).toHaveAttribute("aria-controls", list.id);

    fireEvent.click(toggle);
    expect(list.querySelectorAll("li")).toHaveLength(25);
    expect(screen.getByText("Category 25")).toBeInTheDocument();
    const less = screen.getByRole("button", { name: "Show fewer" });
    expect(less).toHaveAttribute("aria-expanded", "true");

    fireEvent.click(less);
    expect(list.querySelectorAll("li")).toHaveLength(5);
    expect(screen.getByRole("button", { name: "+20 more" })).toHaveAttribute("aria-expanded", "false");
  });

  it("has no toggle at five categories or fewer", () => {
    render(<TokenHeader detail={withCategories(many.slice(0, 5))} />);
    expect(screen.getByRole("list", { name: "Categories" }).querySelectorAll("li")).toHaveLength(5);
    expect(screen.queryByRole("button", { name: /more/ })).toBeNull();
  });
});

describe("TheRead", () => {
  it("lists the read with Fact and Analysis chips", () => {
    render(
      <TheRead
        statements={[
          { kind: "fact", text: "JUP is down 3.9% today.", refs: [], evidence: [] },
          { kind: "analysis", text: "Trading volume is 0.9× its median day: about normal.", refs: [], evidence: [] },
        ]}
        asOf="2026-12-03T08:00:00Z"
      />,
    );
    expect(screen.getByRole("heading", { name: "The read" })).toBeInTheDocument();
    expect(screen.getByText("JUP is down 3.9% today.").closest("li")).toHaveAttribute("data-kind", "fact");
    expect(document.querySelectorAll('[data-chip="analysis"]')).toHaveLength(1);
  });

  it("renders nothing without statements", () => {
    const { container } = render(<TheRead statements={[]} />);
    expect(container).toBeEmptyDOMElement();
  });
});
