import type { SolRelativeRow } from "@/lib/api/types";

export type Dot = { row: SolRelativeRow; cx: number; cy: number };
export type Tick = { value: number; x: number; label: boolean };
export type Box = { x0: number; x1: number; y0: number; y1: number };
/** A placed direct label: text baseline at (x, y), with its estimated bounding box. */
export type Label = { dot: Dot; x: number; y: number; anchor: "start" | "middle" | "end"; box: Box };
export type SwarmLayout = {
  width: number;
  height: number;
  r: number;
  top: number;
  axisY: number;
  x: (v: number) => number;
  band: [number, number];
  solX: number;
  zeroX: number | null;
  ticks: Tick[];
  dots: Dot[];
  /** Direct labels for the lowest and highest changes, placed so that none overlap. */
  labels: Label[];
};

/** Approximate glyph metrics for the 11.5px chart text (symbols are mostly capitals). */
const CHAR_W = 7.6;
const ASCENT = 10;
const DESCENT = 3;

const overlaps = (a: Box, b: Box) => a.x0 < b.x1 && b.x0 < a.x1 && a.y0 < b.y1 && b.y0 < a.y1;

/**
 * Place a label for each dot, most extreme first. Each label tries above its dot, then below, then
 * above or below the stack beneath it. A label that would collide with one already placed, or with
 * another dot, is dropped (the tooltip and the table still name it). The most extreme dot on each
 * side is always labelled, drawn with a halo if it must sit over other dots.
 */
function placeLabels(order: Dot[], always: Set<Dot>, dots: Dot[], r: number, width: number, yMin: number, yMax: number): Label[] {
  const placed: Label[] = [];
  const dotBox = (p: Dot): Box => ({ x0: p.cx - r, x1: p.cx + r, y0: p.cy - r, y1: p.cy + r });
  for (const dot of order) {
    const w = dot.row.symbol.length * CHAR_W;
    const anchor: Label["anchor"] = dot.cx < 40 ? "start" : dot.cx > width - 40 ? "end" : "middle";
    const x0 = anchor === "start" ? dot.cx : anchor === "end" ? dot.cx - w : dot.cx - w / 2;
    // Above or below the dot, then above or below the whole stack under the label's width.
    const xa = Math.max(0, x0);
    const xb = Math.min(width, x0 + w);
    const under = dots.filter((d) => d.cx + r > xa && d.cx - r < xb);
    const stackTop = Math.min(...under.map((d) => d.cy)) - r;
    const stackBottom = Math.max(...under.map((d) => d.cy)) + r;
    const ys = [dot.cy - r - 6, dot.cy + r + 4 + ASCENT, stackTop - 3 - DESCENT, stackBottom + 3 + ASCENT];
    const candidates = ys.map((y) => ({
      dot,
      x: dot.cx,
      y,
      anchor,
      box: { x0: xa, x1: xb, y0: y - ASCENT, y1: y + DESCENT },
    }));
    const free = (l: Label) => l.box.y0 >= yMin && l.box.y1 <= yMax && !placed.some((p) => overlaps(p.box, l.box));
    const clear = (l: Label) => free(l) && !dots.some((d) => d !== dot && overlaps(dotBox(d), l.box));
    const pick = candidates.find(clear) ?? (always.has(dot) ? (candidates.find(free) ?? candidates[0]) : undefined);
    if (pick) placed.push(pick);
  }
  return placed;
}

/**
 * Beeswarm layout on 24h change: dots binned by pixel column and stacked outward from the centre
 * line, nearest-to-SOL first. Pure, so it can be unit tested.
 */
export function layoutSwarm(rows: SolRelativeRow[], sol: number, bandPts: number, width: number): SwarmLayout {
  const small = width < 640;
  const r = small ? 3 : 5;
  const d = 2 * r + 2;
  const vals = rows.map((x) => x.change_24h_pct);
  const span0 = Math.max(...vals, sol + bandPts) - Math.min(...vals, sol - bandPts);
  const step = span0 > 30 ? 10 : span0 > 12 ? 5 : 2;
  const lo = Math.floor(Math.min(...vals, sol - bandPts) / step) * step;
  const hi = Math.ceil(Math.max(...vals, sol + bandPts) / step) * step || step;
  const pl = 8;
  const pr = 8;
  const x = (v: number) => pl + ((v - lo) / (hi - lo || 1)) * (width - pl - pr);

  const bins = new Map<number, SolRelativeRow[]>();
  rows
    .slice()
    .sort((a, b) => Math.abs(a.rel_pts) - Math.abs(b.rel_pts))
    .forEach((row) => {
      const k = Math.round(x(row.change_24h_pct) / d);
      const list = bins.get(k) ?? [];
      list.push(row);
      bins.set(k, list);
    });
  let maxStack = 1;
  bins.forEach((a) => (maxStack = Math.max(maxStack, a.length)));
  const half = Math.ceil(maxStack / 2) * d + 4;
  const top = small ? 22 : 40;
  const cy = top + half + 8;
  const axisY = cy + half + 8;
  const height = axisY + 22;
  const dots: Dot[] = [];
  bins.forEach((arr, k) =>
    arr.forEach((row, i) => {
      const off = i === 0 ? 0 : Math.ceil(i / 2) * d * (i % 2 ? -1 : 1);
      dots.push({ row, cx: Math.min(width - pr, Math.max(pl, k * d)), cy: cy + off });
    }),
  );

  const ticks: Tick[] = [];
  for (let v = lo; v <= hi + 1e-9; v += step) {
    const xx = x(v);
    ticks.push({ value: v, x: xx, label: xx > 16 && xx < width - 16 && (!small || v % (step * 2) === 0 || step === 10) });
  }

  const sorted = dots.slice().sort((a, b) => a.row.change_24h_pct - b.row.change_24h_pct);
  const nl = small ? 1 : 2;
  const lowest = sorted.slice(0, nl);
  const highest = sorted.slice(-nl).reverse();
  // Most extreme first, alternating sides, so the outermost names win any collision.
  const order: Dot[] = [];
  for (let i = 0; i < nl; i++) for (const p of [lowest[i], highest[i]]) if (p && !order.includes(p)) order.push(p);
  const labels = placeLabels(order, new Set([lowest[0], highest[0]]), dots, r, width, top - 10, axisY);

  return {
    width,
    height,
    r,
    top,
    axisY,
    x,
    band: [x(sol - bandPts), x(sol + bandPts)],
    solX: x(sol),
    zeroX: lo <= 0 && hi >= 0 ? x(0) : null,
    ticks,
    dots,
    labels,
  };
}
