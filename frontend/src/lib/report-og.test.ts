import { describe, expect, it } from "vitest";
import { ogContent } from "./report-og";

const base = {
  title: "Jupiter (JUP) research report",
  subject: { symbol: "JUP", name: "Jupiter", mint: "m" },
  generated_at: "2026-12-02T14:05:00+00:00",
  sections: [
    { id: "summary", heading: "Summary", statements: [{ kind: "analysis", text: "An analysis sentence.", refs: [] }] },
    { id: "market", heading: "Market", statements: [{ kind: "fact", text: "Price is $0.82, up 3.1% in 24 hours.", refs: [] }] },
  ],
};

describe("ogContent", () => {
  it("uses symbol, name, UTC date and the first stored fact", () => {
    const c = ogContent(base as never);
    expect(c.symbol).toBe("JUP");
    expect(c.name).toBe("Jupiter");
    expect(c.date).toBe("2 Dec 2026");
    expect(c.headline).toBe("Price is $0.82, up 3.1% in 24 hours.");
    expect(c.footer).toBe("SID · Data: CoinGecko");
  });
  it("truncates a long headline", () => {
    const long = { ...base, sections: [{ id: "x", heading: "x", statements: [{ kind: "fact", text: "w ".repeat(200), refs: [] }] }] };
    expect(ogContent(long as never).headline.length).toBeLessThanOrEqual(160);
  });
  it("falls back when there is no fact", () => {
    const c = ogContent({ ...base, sections: [] } as never);
    expect(c.headline).toBe("Research report on Jupiter (JUP), a Solana token.");
  });
});
