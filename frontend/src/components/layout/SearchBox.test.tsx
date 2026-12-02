import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

import { SearchBox } from "./SearchBox";

const MINT = "So11111111111111111111111111111111111111112";
const results = {
  kind: "text",
  query: "jup",
  tokens: [{ mint: "JUPy", symbol: "JUP", name: "Jupiter", tracking: "core" }],
  pools: [{ address: "PoolAddr", name: "JUP / SOL", dex: "orca", reserve_usd: 1000 }],
};

let fetchMock: ReturnType<typeof vi.fn>;

beforeEach(() => {
  vi.useFakeTimers();
  push.mockReset();
  fetchMock = vi.fn(async () => new Response(JSON.stringify(results), { status: 200 }));
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

function type(value: string) {
  fireEvent.change(screen.getByRole("combobox"), { target: { value } });
}

describe("SearchBox", () => {
  it("does not fetch under 2 characters", async () => {
    render(<SearchBox />);
    type("j");
    await act(async () => {
      await vi.advanceTimersByTimeAsync(500);
    });
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("debounces then fetches and lists results", async () => {
    render(<SearchBox />);
    type("ju");
    type("jup");
    await act(async () => {
      await vi.advanceTimersByTimeAsync(200);
    });
    expect(fetchMock).not.toHaveBeenCalled();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(100);
    });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/search?q=jup");
    expect(screen.getAllByRole("option")).toHaveLength(2);

    const input = screen.getByRole("combobox");
    fireEvent.keyDown(input, { key: "ArrowDown" });
    fireEvent.keyDown(input, { key: "ArrowDown" });
    fireEvent.keyDown(input, { key: "Enter" });
    expect(push).toHaveBeenCalledWith("/pool/PoolAddr");
  });

  it("navigates to the token page on Enter for a mint address", async () => {
    render(<SearchBox />);
    type(MINT);
    fireEvent.keyDown(screen.getByRole("combobox"), { key: "Enter" });
    expect(push).toHaveBeenCalledWith(`/token/${MINT}`);
  });
});
