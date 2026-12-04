import type { EvidenceItem } from "@/lib/api/types";
import { formatUtc } from "@/lib/report-format";

const GROUPS: { kind: EvidenceItem["kind"]; heading: string }[] = [
  { kind: "trade", heading: "Trades (a sample of the largest in the window)" },
  { kind: "wallet", heading: "Wallets" },
  { kind: "pool", heading: "Pools" },
  { kind: "quote", heading: "Quotes" },
  { kind: "source", heading: "Sources" },
];

/** Where an evidence item points: a Solscan page for trades, wallets and pools, the URL for sources. */
export function evidenceHref(item: EvidenceItem): string | null {
  switch (item.kind) {
    case "trade":
      return `https://solscan.io/tx/${item.ref}`;
    case "wallet":
    case "pool":
      return `https://solscan.io/account/${item.ref}`;
    case "source":
      return item.ref.startsWith("https://") ? item.ref : null;
    default:
      return null;
  }
}

/** One evidence row: the label (a link when it points somewhere), its source and observed time. */
export function EvidenceRow({ item }: { item: EvidenceItem }) {
  const href = evidenceHref(item);
  return (
    <li data-evidence-id={item.id} className="space-y-0.5 text-[13px] leading-snug">
      {href ? (
        <a href={href} target="_blank" rel="noreferrer noopener" className="link-u text-fg">
          {item.label}
        </a>
      ) : (
        <span className="text-fg">{item.label}</span>
      )}
      {/* Print shows the target as text, since a printed link cannot be followed. */}
      {href && <span className="num hidden break-all text-muted print:inline"> {href}</span>}
      <span className="block text-muted">
        {item.source}
        {item.observed_at ? ` · observed ${formatUtc(item.observed_at)}` : ""}
      </span>
    </li>
  );
}

/** The report's evidence, grouped by kind. Always expanded, so it prints in full. */
export function EvidenceList({ evidence }: { evidence: EvidenceItem[] }) {
  return (
    <div className="space-y-6" data-testid="evidence-list">
      {GROUPS.map(({ kind, heading }) => {
        const items = evidence.filter((e) => e.kind === kind);
        if (items.length === 0) return null;
        return (
          <div key={kind} data-evidence-group={kind} className="space-y-2">
            <h3 className="text-[13px] font-semibold uppercase tracking-wide text-muted">
              {heading} ({items.length})
            </h3>
            <ul className="grid gap-3">
              {items.map((e) => (
                <EvidenceRow key={e.id} item={e} />
              ))}
            </ul>
          </div>
        );
      })}
    </div>
  );
}
