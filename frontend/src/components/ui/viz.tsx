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
 * Small vertical bars, baseline at the bottom. `tones` picks each bar's colour (default
 * all `tone`). `reference` draws a horizontal rule at that value (e.g. a median).
 */
export function MiniBars({
  values,
  tone = "series",
  tones,
  reference,
  label,
  className,
}: {
  values: number[];
  tone?: Tone;
  tones?: Tone[];
  reference?: number | null;
  label?: string;
  className?: string;
}) {
  const vals = values.map((v) => (Number.isFinite(v) ? Math.max(0, v) : 0));
  if (vals.length === 0) return null;
  const w = 300;
  const h = 64;
  const gap = vals.length > 10 ? 5 : 8;
  const max = Math.max(...vals, reference ?? 0, 1e-9);
  const bw = (w - gap * (vals.length - 1)) / vals.length;
  const refY = reference != null && Number.isFinite(reference) ? h - (reference / max) * (h - 2) : null;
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
      {vals.map((v, i) => {
        const bh = Math.max(1, (v / max) * (h - 2));
        return (
          <rect
            key={i}
            x={(i * (bw + gap)).toFixed(2)}
            y={(h - bh).toFixed(2)}
            width={bw.toFixed(2)}
            height={bh.toFixed(2)}
            rx={2}
            style={{ fill: toneVar(tones?.[i] ?? tone) }}
          />
        );
      })}
      {refY != null && (
        <line x1={0} x2={w} y1={refY} y2={refY} style={{ stroke: "var(--text)" }} strokeOpacity={0.6} strokeWidth={1} vectorEffect="non-scaling-stroke" />
      )}
    </svg>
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
