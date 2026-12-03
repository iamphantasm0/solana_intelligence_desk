import { describe, expect, it } from "vitest";
import { apiQuery, discoverHref, parseDiscoverParams } from "./discover-params";

describe("parseDiscoverParams", () => {
  it("uses defaults for empty input", () => {
    expect(parseDiscoverParams({})).toEqual({ sort: "market_cap", order: "desc", page: 1, per_page: 50 });
  });
  it("clamps per_page to 100", () => {
    expect(parseDiscoverParams({ per_page: "10000" }).per_page).toBe(100);
    expect(parseDiscoverParams({ per_page: "0" }).per_page).toBe(1);
  });
  it("falls back for a bad sort or order", () => {
    const p = parseDiscoverParams({ sort: "bogus", order: "sideways" });
    expect(p.sort).toBe("market_cap");
    expect(p.order).toBe("desc");
  });
  it("clamps page to at least 1 and ignores junk", () => {
    expect(parseDiscoverParams({ page: "0" }).page).toBe(1);
    expect(parseDiscoverParams({ page: "-4" }).page).toBe(1);
    expect(parseDiscoverParams({ page: "abc" }).page).toBe(1);
    expect(parseDiscoverParams({ page: "3.5" }).page).toBe(1);
  });
  it("accepts the indicator sorts", () => {
    expect(parseDiscoverParams({ sort: "volume_vs_median" }).sort).toBe("volume_vs_median");
    expect(parseDiscoverParams({ sort: "dex_vol_liq" }).sort).toBe("dex_vol_liq");
    expect(discoverHref({ sort: "dex_vol_liq", order: "desc", page: 1, per_page: 50 })).toBe("/discover?sort=dex_vol_liq");
  });
  it("takes the first of repeated params", () => {
    expect(parseDiscoverParams({ sort: ["volume_24h", "x"] }).sort).toBe("volume_24h");
  });
  it("accepts valid values", () => {
    expect(parseDiscoverParams({ sort: "change_24h", order: "asc", page: "2", per_page: "25" })).toEqual({
      sort: "change_24h",
      order: "asc",
      page: 2,
      per_page: 25,
    });
  });
});

describe("hrefs", () => {
  it("omits defaults", () => {
    expect(discoverHref({ sort: "market_cap", order: "desc", page: 1, per_page: 50 })).toBe("/discover");
    expect(discoverHref({ sort: "change_24h", order: "desc", page: 2, per_page: 50 })).toBe(
      "/discover?sort=change_24h&page=2",
    );
  });
  it("builds a full api query", () => {
    expect(apiQuery({ sort: "volume_24h", order: "asc", page: 3, per_page: 20 })).toBe(
      "sort=volume_24h&order=asc&page=3&per_page=20",
    );
  });
});
