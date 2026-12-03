import type { SolRelativeRow } from "@/lib/api/types";

export type Dot = { row: SolRelativeRow; cx: number; cy: number };
export type Tick = { value: number; x: number; label: boolean };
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
  /** Dots to label directly: the lowest and highest changes. */
  labelled: Dot[];
};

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
  const pick = [...sorted.slice(0, nl), ...sorted.slice(-nl)];
  const labelled = pick.filter((p, i) => pick.indexOf(p) === i);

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
    labelled,
  };
}
