import Link from "next/link";
import { AsOfBadge } from "@/components/data/AsOfBadge";
import { ChangePill } from "@/components/data/ChangePill";
import { Unavailable } from "@/components/data/Unavailable";
import { TokenSparkline } from "@/components/token/TokenSparkline";
import { BigFigure } from "@/components/ui/BigFigure";
import { Card } from "@/components/ui/Card";
import { formatUsd } from "@/lib/format";
import type { Section, TokenRow } from "@/lib/api/types";

export const SOL_MINT = "So11111111111111111111111111111111111111112";

export function SolHero({ section }: { section: Section<TokenRow> }) {
  const row = section.data;
  if (!row) {
    return (
      <Card title="SOL" className="h-full">
        <Unavailable reason={section.reason} lastUpdated={section.as_of} />
      </Card>
    );
  }
  const m = row.market;
  return (
    <BigFigure
      className="h-full"
      label={
        <Link href={`/token/${SOL_MINT}`} className="link-u">
          SOL price
        </Link>
      }
      source={<AsOfBadge asOf={section.as_of} stale={section.stale} />}
      value={formatUsd(m?.price_usd ?? row.onchain?.price_usd)}
      sub={
        <>
          <ChangePill value={m?.change_24h_pct} digits={1} /> 24h, <ChangePill value={m?.change_7d_pct} digits={1} /> 7d
        </>
      }
      context={
        <span className="text-muted">
          Market cap <span className="num text-fg">{formatUsd(m?.market_cap_usd)}</span>, 24h volume{" "}
          <span className="num text-fg">{formatUsd(m?.volume_24h_usd)}</span>
        </span>
      }
      viz={<TokenSparkline mint={SOL_MINT} field="prices" tone={(m?.change_7d_pct ?? 0) < 0 ? "down" : "up"} />}
    />
  );
}
