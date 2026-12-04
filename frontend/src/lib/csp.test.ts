import { describe, expect, it } from "vitest";
import { buildCsp, CSP_HEADER } from "./csp";

describe("buildCsp", () => {
  const csp = buildCsp("abc123", false);
  it("is report-only", () => expect(CSP_HEADER).toBe("Content-Security-Policy-Report-Only"));
  it("uses the per-request nonce for scripts", () => expect(csp).toContain("script-src 'self' 'nonce-abc123'"));
  it("has the lockdown directives", () => {
    for (const d of ["default-src 'self'", "frame-ancestors 'none'", "base-uri 'self'", "form-action 'self'", "object-src 'none'", "connect-src 'self'"])
      expect(csp).toContain(d);
  });
  it("allows eval only in dev", () => {
    expect(csp).not.toContain("unsafe-eval");
    expect(buildCsp("x", true)).toContain("'unsafe-eval'");
  });
});
