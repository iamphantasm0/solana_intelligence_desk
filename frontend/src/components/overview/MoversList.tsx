import Link from "next/link";
import { AsOfBadge } from "@/components/data/AsOfBadge";
import { ChangePill } from "@/components/data/ChangePill";
import { TokenIcon } from "@/components/data/TokenIcon";
import { Unavailable } from "@/components/data/Unavailable";
import { formatUsd } from "@/lib/format";
import type { Section, TokenRow } from "@/lib/api/types";
import { Panel } from "./Panel";

type Props = { kind: "gainers" | "losers"; section: Section<TokenRow[]> };

export function MoversList({ kind, section }: Props) {
  const title = kind === "gainers" ? "Top gainers" : "Top losers";
  const rows = section.data;
  return (
    <Panel
      title={title}
      aside={<AsOfBadge asOf={section.as_of} stale={section.stale} />}
      caption="Tokens with at least $50k on-chain liquidity"
      className="h-full"
    >
      {rows == null ? (
        <Unavailable reason={section.reason} lastUpdated={section.as_of} />
      ) : rows.length === 0 ? (
        <p className="py-6 text-center text-sm text-muted">
          {kind === "gainers" ? "No gainers right now" : "No losers right now"}
        </p>
      ) : (
        <ul className="-my-1.5 divide-y divide-line">
          {rows.map((t) => (
            <li key={t.mint}>
              <Link
                href={`/token/${t.mint}`}
                className="-mx-2 flex items-center gap-3 rounded-sm px-2 py-2 hover:bg-hover"
              >
                <TokenIcon src={t.image_url ?? t.market?.image_url} symbol={t.symbol} />
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium">{t.symbol}</span>
                  <span className="block truncate text-xs text-muted">{t.name}</span>
                </span>
                <span className="text-right">
                  <span className="block">{formatUsd(t.market?.price_usd ?? t.onchain?.price_usd)}</span>
                  <ChangePill value={t.market?.change_24h_pct} className="text-xs" />
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}
