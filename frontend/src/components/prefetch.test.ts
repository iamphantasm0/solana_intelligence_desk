import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

function sources(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) return sources(p);
    return /\.tsx$/.test(name) && !/\.test\./.test(name) ? [p] : [];
  });
}

// Prefetching a /wallet/ or /pool/ page renders it server-side, which spends the visitor's per-IP
// upstream budget and gets the next real click rate limited. Those links must opt out.
describe("links to /wallet/ and /pool/ pages", () => {
  it("never prefetch", () => {
    const offenders: string[] = [];
    for (const file of sources(join(__dirname, ".."))) {
      const text = readFileSync(file, "utf8");
      for (const m of text.matchAll(/<Link\b[^>]*?>/g)) {
        if (/href=\{`\/(wallet|pool)\//.test(m[0]) && !m[0].includes("prefetch={false}")) offenders.push(file);
      }
    }
    expect(offenders).toEqual([]);
  });
});
