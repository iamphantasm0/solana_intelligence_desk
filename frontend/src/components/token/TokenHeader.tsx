import { AsOfBadge } from "@/components/data/AsOfBadge";
import { TokenIcon } from "@/components/data/TokenIcon";
import type { TokenDetail } from "@/lib/api/types";
import { shortAddress } from "@/lib/format";
import { CopyButton } from "./CopyButton";
import { ExternalLinks } from "./ExternalLinks";

/** Serif token name with its symbol, then mint, external links and freshness on the right. */
export function TokenHeader({ detail }: { detail: TokenDetail }) {
  const { meta, notices } = detail;
  return (
    <header className="mt-7 mb-6 space-y-4 sm:mt-11 sm:mb-[26px]">
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-4">
        <div className="flex min-w-0 items-center gap-4">
          <TokenIcon src={meta.image_url} symbol={meta.symbol} size={52} eager />
          <h1 className="min-w-0 font-serif text-[40px] leading-none tracking-[-0.01em] break-words sm:text-[60px]">
            {meta.name}
            <span className="num ml-2.5 align-[0.75em] text-[15px] font-medium tracking-normal text-muted">{meta.symbol}</span>
          </h1>
        </div>
        <div className="flex flex-wrap items-center gap-x-3.5 gap-y-1.5 text-[13px] text-muted">
          <span className="inline-flex items-center gap-2">
            Mint
            <span title={meta.mint} className="num">
              {shortAddress(meta.mint, 4, 4)}
            </span>
            <CopyButton value={meta.mint} />
          </span>
          <ExternalLinks links={detail.links} />
          <AsOfBadge asOf={detail.as_of} stale={detail.stale} />
        </div>
      </div>
      {meta.categories.length > 0 && (
        <ul className="flex flex-wrap gap-1.5" aria-label="Categories">
          {meta.categories.map((c) => (
            <li key={c} className="rounded-full border border-line px-2.5 py-0.5 text-xs text-muted">
              {c}
            </li>
          ))}
        </ul>
      )}
      {notices.length > 0 && (
        <div
          role="note"
          data-testid="token-notices"
          className="flex gap-2.5 rounded-[10px] border border-line bg-raised px-3.5 py-2.5 text-[13px]"
        >
          <span aria-hidden="true" className="mt-[5px] size-2 flex-none rotate-45 rounded-[1px] border-[1.5px] border-muted" />
          <div className="space-y-1">
            {notices.map((n) => (
              <p key={n}>{n}</p>
            ))}
          </div>
        </div>
      )}
    </header>
  );
}
