"use client";

import { useEffect, useRef, useState } from "react";
import type { SolRelative } from "@/lib/api/types";
import { formatPct } from "@/lib/format";
import { layoutSwarm } from "./swarm-layout";

export const GROUP_TONE = { below: "var(--down)", with: "var(--mid)", above: "var(--series)" } as const;

const pct = (n: number, digits = 1) => formatPct(n, { sign: true, digits });
const pts = (n: number) => `${n >= 0 ? "+" : "−"}${Math.abs(n).toFixed(1)} pts`;

/**
 * Every mover's 24h change as a dot, against SOL's change and the "moved with SOL" band. Drawn
 * client side at the measured width; the server renders a placeholder of the same height.
 */
export function SolSwarm({ data }: { data: SolRelative }) {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    setWidth(el.clientWidth);
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(() => setWidth(el.clientWidth));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const sol = data.sol_change_24h_pct;
  const labels = Object.fromEntries(data.groups.map((g) => [g.id, g.label]));
  const summary = `24h change of ${data.n} tracked tokens against SOL's ${pct(sol)}. ${data.answer.text}`;
  const L = width > 0 && data.rows.length > 0 ? layoutSwarm(data.rows, sol, data.band_pts, width) : null;
  const small = width < 640;

  return (
    <div ref={ref} className="w-full">
      {!L ? (
        <div className="h-[180px]" aria-hidden="true" />
      ) : (
        <svg width={L.width} height={L.height} role="img" aria-label={summary} className="block text-[11.5px]">
          <rect
            x={L.band[0]}
            y={L.top - 6}
            width={Math.max(2, L.band[1] - L.band[0])}
            height={L.axisY - L.top + 6}
            rx={4}
            style={{ fill: "var(--raised)" }}
          />
          {L.ticks.map((t) => (
            <g key={t.value}>
              <line
                x1={t.x}
                x2={t.x}
                y1={L.top - 6}
                y2={L.axisY}
                style={{ stroke: t.value === 0 ? "var(--muted)" : "var(--line)" }}
                strokeWidth={1}
              />
              {t.label && (
                <text x={t.x} y={L.axisY + 16} textAnchor="middle" style={{ fill: "var(--muted)" }} className="num">
                  {t.value === 0 ? "0%" : formatPct(t.value, { sign: true, digits: 0 })}
                </text>
              )}
            </g>
          ))}
          <line x1={L.solX} x2={L.solX} y1={L.top - 6} y2={L.axisY} style={{ stroke: "var(--text)" }} strokeWidth={1.5} />
          <text x={L.solX} y={L.top - 14} textAnchor="middle" fontWeight={600} style={{ fill: "var(--text)" }}>
            SOL {pct(sol)}
          </text>
          {!small && (
            <>
              <text x={L.band[0] - 10} y={L.top - 14} textAnchor="end" style={{ fill: "var(--muted)" }}>
                {labels.below}
              </text>
              <text x={L.band[1] + 10} y={L.top - 14} style={{ fill: "var(--muted)" }}>
                {labels.above}
              </text>
            </>
          )}
          {L.dots.map((p) => (
            <circle
              key={p.row.mint}
              cx={p.cx}
              cy={p.cy}
              r={L.r}
              style={{ fill: GROUP_TONE[p.row.group], stroke: "var(--surface)" }}
              strokeWidth={2}
            >
              <title>{`${p.row.symbol} ${pct(p.row.change_24h_pct)} (${pts(p.row.rel_pts)} vs SOL)`}</title>
            </circle>
          ))}
          {L.labels.map((l) => (
            <text
              key={`l-${l.dot.row.mint}`}
              x={l.x}
              y={l.y}
              textAnchor={l.anchor}
              paintOrder="stroke"
              strokeWidth={3}
              strokeLinejoin="round"
              style={{ fill: "var(--text)", stroke: "var(--surface)" }}
            >
              {l.dot.row.symbol}
            </text>
          ))}
        </svg>
      )}
    </div>
  );
}

/** The same data as a table: the chart's text alternative. */
export function SolTable({ data }: { data: SolRelative }) {
  const labels = Object.fromEntries(data.groups.map((g) => [g.id, g.label]));
  const rows = data.rows.slice().sort((a, b) => b.change_24h_pct - a.change_24h_pct);
  return (
    <details className="px-5 pb-3 text-xs text-muted">
      <summary className="w-fit cursor-pointer rounded-sm select-none hover:text-fg">View as a table</summary>
      <div className="relative mt-2 max-h-72 overflow-auto">
        <table className="tbl">
          <caption className="sr-only">24h change of each token against SOL</caption>
          <thead>
            <tr>
              <th scope="col">Token</th>
              <th scope="col" data-numeric="">
                24h change
              </th>
              <th scope="col" data-numeric="">
                Against SOL
              </th>
              <th scope="col">Group</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.mint}>
                <td>{r.symbol}</td>
                <td data-numeric="">{pct(r.change_24h_pct)}</td>
                <td data-numeric="">{pts(r.rel_pts)}</td>
                <td>{labels[r.group]}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}
