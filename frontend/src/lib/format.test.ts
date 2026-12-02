import { describe, expect, it } from "vitest";
import {
  formatAsOf,
  formatCompact,
  formatNumber,
  formatPct,
  formatRelativeTime,
  formatUsd,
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

  it("formats time and addresses", () => {
    const now = Date.parse("2026-12-02T12:10:00Z");
    expect(formatRelativeTime("2026-12-02T12:08:00Z", now)).toBe("2 min ago");
    expect(formatRelativeTime(null, now)).toBe("—");
    expect(formatAsOf("2026-12-02T12:04:30Z")).toBe("12:04 UTC");
    expect(shortAddress("So11111111111111111111111111111111111111112")).toBe("So11…1112");
  });
});
