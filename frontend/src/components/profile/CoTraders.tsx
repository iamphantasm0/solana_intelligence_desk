import Link from "next/link";
import { Card } from "@/components/ui/Card";
import type { CoTraderRow } from "@/lib/api/types";
import { shortAddress } from "@/lib/format";

/**
 * Other wallets seen trading the same tokens within 10 minutes of this one. A timing signal
 * over trades SID has stored: the caveat is part of the card, not a footnote.
 */
export function CoTraders({ rows, unavailable = false }: { rows: CoTraderRow[]; unavailable?: boolean }) {
  return (
    <Card title="Seen trading alongside" source="Computed from CoinGecko trades SID has stored">
      <p className="mb-3 text-[13px] text-muted">
        Co-timing is not common ownership: these wallets traded the same tokens at about the same time, and that is all
        this shows. Based on trades SID has seen; ±10 min, 3+ tokens, last 30 days.
      </p>
      {unavailable ? (
        <p role="status" className="text-sm text-muted">
          This signal is temporarily unavailable.
        </p>
      ) : rows.length === 0 ? (
        <p role="status" className="text-sm text-muted">
          No wallet traded alongside this one on 3 or more tokens in the trades SID has seen.
        </p>
      ) : (
        <ul className="space-y-3" data-testid="co-traders">
          {rows.map((r) => (
            <li key={r.address} className="rounded-lg border border-line bg-raised px-3 py-2.5">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <Link href={`/wallet/${r.address}`} prefetch={false} className="num text-[14px] font-medium hover:underline" title={r.address}>
                  {shortAddress(r.address)}
                </Link>
                <a href={r.explorer_url} target="_blank" rel="noopener noreferrer" className="link-u text-xs">
                  View on Solscan
                </a>
                <span className="ml-auto text-xs text-muted">
                  {r.token_count} tokens · {r.paired_trades} paired {r.paired_trades === 1 ? "trade" : "trades"}
                </span>
              </div>
              <ul className="mt-2 flex flex-wrap gap-1.5">
                {r.tokens.map((t) => (
                  <li key={t.mint}>
                    <Link
                      href={`/token/${t.mint}`}
                      title={t.mint}
                      className="num inline-block rounded-full border border-line px-2 py-0.5 text-xs hover:underline"
                    >
                      {t.symbol ?? shortAddress(t.mint)}
                    </Link>
                  </li>
                ))}
              </ul>
              <details className="mt-2">
                <summary className="cursor-pointer text-xs text-muted">Evidence ({r.evidence.length} transactions)</summary>
                <ul className="mt-1.5 flex flex-wrap gap-x-3 gap-y-1">
                  {r.evidence.map((e) => (
                    <li key={e.tx_hash}>
                      <a
                        href={e.explorer_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="link-u num text-xs"
                        aria-label={`Transaction ${e.tx_hash.slice(0, 8)} on Solscan`}
                      >
                        {e.tx_hash.slice(0, 4)}…{e.tx_hash.slice(-4)}
                      </a>
                    </li>
                  ))}
                </ul>
              </details>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
