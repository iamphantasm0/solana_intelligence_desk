import { describe, expect, it } from "vitest";
import {
  formatAsOf,
  formatCompact,
  formatDex,
  formatNumber,
  formatPct,
  formatRatio,
  formatRelativeTime,
  formatShare,
  formatUsd,
  formatUsdCompact,
  formatVsMedian,
  shortAddress,
} from "./format";

const bad = [null, undefined, NaN, Infinity, -Infinity];

describe("format", () => {
  it.each(bad)("returns a dash for %s", (v) => {
    expect(formatUsd(v)).toBe("—");
    expect(formatCompact(v)).toBe("—");
    expect(formatPct(v)).toBe("—");
    expect(formatNumber(v)).toBe("—");
  });

  it("formats USD", () => {
    expect(formatUsd(1234567)).toBe("$1.23M");
    expect(formatUsd(4_560_000_000)).toBe("$4.56B");
    expect(formatUsd(1234.5)).toBe("$1,234.50");
    expect(formatUsd(0)).toBe("$0.00");
    expect(formatUsd(-2500)).toBe("-$2,500.00");
  });

  it("formats USD compactly for tables", () => {
    expect(formatUsdCompact(452835.78)).toBe("$453K");
    expect(formatUsdCompact(12345)).toBe("$12.3K");
    expect(formatUsdCompact(999_600)).toBe("$1M");
    expect(formatUsdCompact(1234567)).toBe("$1.23M");
    expect(formatUsdCompact(4_560_000_000)).toBe("$4.56B");
    expect(formatUsdCompact(512.34)).toBe("$512.34");
    expect(formatUsdCompact(-2500)).toBe("-$2.5K");
    expect(formatUsdCompact(null)).toBe("—");
  });

  it("keeps significant digits for small prices", () => {
    expect(formatUsd(0.00001234)).toBe("$0.00001234");
    expect(formatUsd(0.5)).toBe("$0.5000");
  });

  it("formats compact numbers", () => {
    expect(formatCompact(1234567)).toBe("1.23M");
    expect(formatCompact(950)).toBe("950");
  });

  it("formats percentages with optional sign", () => {
    expect(formatPct(12.345, { sign: true })).toBe("+12.35%");
    expect(formatPct(12.34)).toBe("12.34%");
    expect(formatPct(-3.2, { sign: true })).toBe("-3.20%");
    expect(formatPct(0, { sign: true })).toBe("0.00%");
  });

  it("formats indicator values", () => {
    expect(formatVsMedian(2)).toBe("+200% vs 7-day median");
    expect(formatVsMedian(-0.3)).toBe("-30% vs 7-day median");
    expect(formatVsMedian(0)).toBe("0% vs 7-day median");
    expect(formatVsMedian(null)).toBe("—");
    expect(formatRatio(1.2345)).toBe("1.23");
    expect(formatRatio(undefined)).toBe("—");
    expect(formatShare(0.625)).toBe("62.5%");
  });

  it("formats time and addresses", () => {
    const now = Date.parse("2026-12-02T12:10:00Z");
    expect(formatRelativeTime("2026-12-02T12:08:00Z", now)).toBe("2 min ago");
    expect(formatRelativeTime(null, now)).toBe("—");
    expect(formatAsOf("2026-12-02T12:04:30Z")).toBe("12:04 UTC");
    expect(shortAddress("So11111111111111111111111111111111111111112")).toBe("So11…1112");
  });

  it("names DEXes for display", () => {
    expect(formatDex("meteora")).toBe("Meteora");
    expect(formatDex("raydium")).toBe("Raydium");
    expect(formatDex("raydium-clmm")).toBe("Raydium CLMM");
    expect(formatDex("orca")).toBe("Orca");
    expect(formatDex("pumpswap")).toBe("PumpSwap");
    expect(formatDex("meteora-dlmm")).toBe("Meteora DLMM");
    expect(formatDex("new-dex_v2")).toBe("New Dex V2");
    expect(formatDex("Raydium CLMM")).toBe("Raydium CLMM"); // already a display name
    expect(formatDex("Meteora DAMM v2")).toBe("Meteora DAMM v2");
    expect(formatDex(null)).toBeNull();
    expect(formatDex("")).toBeNull();
  });
});
