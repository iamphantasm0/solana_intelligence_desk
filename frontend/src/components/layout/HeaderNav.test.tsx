import { describe, expect, it } from "vitest";
import { isCurrent } from "./HeaderNav";

describe("main nav", () => {
  it("highlights only the section the page belongs to", () => {
    expect(isCurrent("/", "/")).toBe(true);
    expect(isCurrent("/discover", "/discover")).toBe(true);
    expect(isCurrent("/reports/jup-1", "/reports")).toBe(true);
  });

  it("highlights nothing on token and pool pages", () => {
    for (const href of ["/", "/discover", "/reports", "/methodology"]) {
      expect(isCurrent("/token/JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN", href)).toBe(false);
      expect(isCurrent("/pool/abc", href)).toBe(false);
    }
  });
});
