import { useId } from "react";
import { cn } from "@/lib/cn";

/** Colour roles a mark can take. Values resolve to tokens, so print and themes follow. */
export type Tone = "up" | "down" | "series" | "mid" | "dim" | "text";
export const toneVar = (t: Tone): string => (t === "text" ? "var(--text)" : `var(--${t})`);

function linePath(values: number[], w: number, h: number, padTop = 0.08, padBot = 0.04): string {
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  const span = hi - lo || 1;
  const step = w / Math.max(1, values.length - 1);
  return values
    .map((v, i) => {
      const y = h * padTop + (1 - (v - lo) / span) * h * (1 - padTop - padBot);
      return `${i ? "L" : "M"}${(i * step).toFixed(2)},${y.toFixed(2)}`;
    })
    .join("");
}

/**
 * Area sparkline filling its box. Decorative by default: the figure it sits under carries
 * the number, so it is hidden from assistive tech unless given a label.
 */
export function Sparkline({
  values,
  tone = "series",
  fillOpacity = 0.14,
  label,
  className,
}: {
  values: number[];
  tone?: Tone;
  fillOpacity?: number;
  label?: string;
  className?: string;
}) {
  const id = useId().replace(/:/g, "");
  const finite = values.filter(Number.isFinite);
  if (finite.length < 2) return null;
  const w = 300;
  const h = 74;
  const d = linePath(finite, w, h, 0.08, 0);
  const color = toneVar(tone);
  return (
    <svg
      viewBox={`0 0 ${w} ${h}`}
      preserveAspectRatio="none"
      width="100%"
      height="100%"
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      focusable="false"
      className={cn("block", className)}
    >
      <defs>
        <linearGradient id={`sp${id}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" style={{ stopColor: color, stopOpacity: fillOpacity }} />
          <stop offset="1" style={{ stopColor: color, stopOpacity: 0 }} />
        </linearGradient>
      </defs>
      <path d={`${d}L${w},${h}L0,${h}Z`} fill={`url(#sp${id})`} />
      <path d={d} fill="none" style={{ stroke: color }} strokeWidth={2} vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
    </svg>
  );
}

/**
 * Small vertical bars with 2px-rounded tops. Positive values rise from the baseline; with any
 * negative value the baseline moves to the middle and negatives hang below it.
 * `tones` colours each bar, `hollow` outlines bars instead of filling them, `titles` gives each
 * bar a hover tooltip, `reference` draws a rule at that value and `log` uses a log scale.
 */
export function MiniBars({
  values,
  tone = "series",
  tones,
  hollow,
  titles,
  reference,
  log = false,
  height = 64,
  gap,
  maxBarWidth,
  label,
  className,
}: {
  values: number[];
  tone?: Tone;
  tones?: Tone[];
  hollow?: boolean[];
  titles?: string[];
  reference?: number | null;
  log?: boolean;
  height?: number;
  gap?: number;
  maxBarWidth?: number;
  label?: string;
  className?: string;
}) {
  const vals = values.map((v) => (Number.isFinite(v) ? v : 0));
  if (vals.length === 0) return null;
  const w = 300;
  const h = height;
  const g = gap ?? (vals.length > 24 ? 1 : vals.length > 10 ? 4 : 8);
  const neg = vals.some((v) => v < 0);
  const zero = neg ? h / 2 : h;
  const room = neg ? h / 2 - 1 : h - 2;
  const pos = vals.map((v) => Math.abs(v)).filter((v) => v > 0);
  let scale: (v: number) => number;
  if (log && pos.length) {
    const lo = Math.log10(Math.min(...pos, reference ?? Infinity));
    const hi = Math.log10(Math.max(...pos, reference ?? 0));
    scale = (v) => (v > 0 ? 0.06 + 0.94 * ((Math.log10(v) - lo) / (hi - lo || 1)) : 0);
  } else {
    const max = Math.max(...vals.map(Math.abs), reference ?? 0, 1e-12);
    scale = (v) => Math.abs(v) / max;
  }
  const bw = Math.min(maxBarWidth ?? Infinity, (w - g * (vals.length - 1)) / vals.length);
  const step = vals.length > 1 ? (w - bw) / (vals.length - 1) : 0;
  const refY = reference != null && Number.isFinite(reference) ? zero - scale(reference) * room : null;
  return (
    <svg
      viewBox={`0 0 ${w} ${h}`}
      preserveAspectRatio="none"
      width="100%"
      height="100%"
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      focusable="false"
      className={cn("block overflow-visible", className)}
    >
      {vals.map((v, i) => {
        const bh = Math.max(1.5, scale(v) * room);
        const y = v >= 0 ? zero - bh : zero;
        const color = toneVar(tones?.[i] ?? tone);
        const open = hollow?.[i];
        return (
          <rect
            key={i}
            x={(i * step).toFixed(2)}
            y={y.toFixed(2)}
            width={bw.toFixed(2)}
            height={bh.toFixed(2)}
            rx={Math.min(2, bw / 2)}
            style={open ? { fill: "none", stroke: color } : { fill: color }}
            strokeWidth={open ? 1.5 : undefined}
            vectorEffect={open ? "non-scaling-stroke" : undefined}
          >
            {titles?.[i] && <title>{titles[i]}</title>}
          </rect>
        );
      })}
      {refY != null && (
        <line
          x1={0}
          x2={w}
          y1={refY}
          y2={refY}
          style={{ stroke: "var(--text)" }}
          strokeOpacity={0.6}
          strokeWidth={1}
          vectorEffect="non-scaling-stroke"
        />
      )}
    </svg>
  );
}

/** Names under a row of bars, one per bar, truncated to fit. */
export function BarNames({ names }: { names: string[] }) {
  return (
    <div
      aria-hidden="true"
      className="num mt-1.5 grid overflow-hidden text-center text-[10.5px] text-muted"
      style={{ gridTemplateColumns: `repeat(${names.length}, minmax(0, 1fr))` }}
    >
      {names.map((n, i) => (
        <span key={i} className="truncate">
          {n}
        </span>
      ))}
    </div>
  );
}

export type Segment = { value: number; tone: Tone; label: string };

/**
 * Proportional bar of segments with a 2px gap and rounded ends. Each segment is named in
 * its title; pair it with a SegLegend so the split is never colour alone.
 */
export function SegBar({ parts, label, height = 8, className }: { parts: Segment[]; label?: string; height?: number; className?: string }) {
  const shown = parts.filter((p) => Number.isFinite(p.value) && p.value > 0);
  if (shown.length === 0) return <div className={cn("rounded bg-dim", className)} style={{ height }} />;
  return (
    <div
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      className={cn("flex gap-0.5", className)}
      style={{ height }}
    >
      {shown.map((p, i) => (
        <span
          key={i}
          title={p.label}
          className={cn(
            "block h-full min-w-0.5",
            shown.length === 1 ? "rounded" : i === 0 ? "rounded-l" : i === shown.length - 1 ? "rounded-r" : "",
          )}
          style={{ flex: `${p.value} 1 0`, background: toneVar(p.tone) }}
        />
      ))}
    </div>
  );
}

/** Labels under a SegBar or MiniBars: left and right (and optional middle) captions. */
export function SegLegend({ left, middle, right }: { left: React.ReactNode; middle?: React.ReactNode; right?: React.ReactNode }) {
  return (
    <div className="mt-1.5 flex justify-between gap-2 text-xs text-muted [&_b]:font-medium [&_b]:text-fg">
      <span>{left}</span>
      {middle != null && <span>{middle}</span>}
      {right != null && <span className="text-right">{right}</span>}
    </div>
  );
}

/** Legend key: a short line (for line series) or dot. */
export function LegendKey({ tone, shape = "line" }: { tone: Tone; shape?: "line" | "dot" }) {
  return (
    <i
      aria-hidden="true"
      className={cn("mr-1.5 inline-block align-middle", shape === "line" ? "h-0.5 w-3 rounded-[1px]" : "size-2 rounded-full")}
      style={{ background: toneVar(tone) }}
    />
  );
}
