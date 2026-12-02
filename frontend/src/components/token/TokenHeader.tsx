import { AsOfBadge } from "@/components/data/AsOfBadge";
import { TokenIcon } from "@/components/data/TokenIcon";
import type { TokenDetail } from "@/lib/api/types";
import { shortAddress } from "@/lib/format";
import { CopyButton } from "./CopyButton";

export function TokenHeader({ detail }: { detail: TokenDetail }) {
  const { meta, notices } = detail;
  return (
    <header className="space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-center gap-3">
          <TokenIcon src={meta.image_url} symbol={meta.symbol} size={48} eager />
          <div>
            <h1 className="text-3xl leading-tight">
              {meta.name} <span className="text-muted">{meta.symbol}</span>
            </h1>
            <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-muted">
              <span title={meta.mint} className="font-mono">
                {shortAddress(meta.mint, 6, 6)}
              </span>
              <CopyButton value={meta.mint} />
            </div>
          </div>
        </div>
        <AsOfBadge asOf={detail.as_of} stale={detail.stale} />
      </div>
      {meta.categories.length > 0 && (
        <ul className="flex flex-wrap gap-1.5" aria-label="Categories">
          {meta.categories.map((c) => (
            <li key={c} className="rounded-sm border border-line bg-sunken px-2 py-0.5 text-xs text-muted">
              {c}
            </li>
          ))}
        </ul>
      )}
      {notices.length > 0 && (
        <div
          role="note"
          data-testid="token-notices"
          className="space-y-1 rounded-sm border border-warn/40 bg-warn/10 px-3 py-2 text-[13px]"
        >
          {notices.map((n) => (
            <p key={n}>{n}</p>
          ))}
        </div>
      )}
    </header>
  );
}
