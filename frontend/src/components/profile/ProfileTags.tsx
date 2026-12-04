import { Card } from "@/components/ui/Card";
import type { WalletTag } from "@/lib/api/types";

const LABEL: Record<WalletTag["tag"], string> = {
  accumulator: "Accumulator",
  distributor: "Distributor",
  frequent_trader: "Frequent trader",
  large_trader: "Large trader",
  early_entrant: "Early entrant",
};

const MEANING: Record<WalletTag["tag"], string> = {
  accumulator: "Bought at least $1,000 more than it sold of one token, in two or more buys.",
  distributor: "Sold at least $1,000 more than it bought of one token, in two or more sells.",
  frequent_trader: "Made 50 or more trades in the window.",
  large_trader: "Median trade of $10,000 or more.",
  early_entrant: "First buy came within 24 hours of the token's top pool being created.",
};

/**
 * Behaviour tags seen in the window. Each is a plain disclosure: the chip shows the evidence
 * count, and opening it lists the transactions behind it.
 */
export function ProfileTags({ tags }: { tags: WalletTag[] }) {
  return (
    <Card title="Behaviour in this window" source="Computed from the trades below">
      {tags.length === 0 ? (
        <p role="status" className="text-sm text-muted">
          No behaviour tags apply to this wallet in the window. Tags describe what the trades show and are not a verdict on
          the wallet.
        </p>
      ) : (
        <ul className="grid gap-3 md:grid-cols-2" data-testid="wallet-tags">
          {tags.map((t) => (
            <li key={`${t.tag}-${t.subject_mint ?? ""}`}>
              <details className="rounded-lg border border-line bg-raised px-3 py-2.5">
                <summary className="flex cursor-pointer flex-wrap items-center gap-x-2 gap-y-1 text-[14px] font-medium">
                  <span data-testid="wallet-tag">{LABEL[t.tag]}</span>
                  {t.subject_symbol && <span className="num text-muted">{t.subject_symbol}</span>}
                  <span className="ml-auto text-xs font-normal text-muted">
                    {t.evidence_count} {t.evidence_count === 1 ? "trade" : "trades"} · {t.window}
                  </span>
                </summary>
                <p className="mt-2 text-[13px] text-muted">{MEANING[t.tag]}</p>
                <ul className="mt-2 flex flex-wrap gap-x-3 gap-y-1">
                  {t.evidence.map((h) => (
                    <li key={h}>
                      <a
                        href={`https://solscan.io/tx/${h}`}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="link-u num text-xs"
                        aria-label={`Transaction ${h.slice(0, 8)} on Solscan`}
                      >
                        {h.slice(0, 4)}…{h.slice(-4)}
                      </a>
                    </li>
                  ))}
                </ul>
                {t.evidence_count > t.evidence.length && (
                  <p className="mt-1.5 text-xs text-muted">Showing the {t.evidence.length} most recent of {t.evidence_count}.</p>
                )}
              </details>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
