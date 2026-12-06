import Link from "next/link";
import type { ReactNode } from "react";
import { CoinGeckoAttribution } from "@/components/attribution/CoinGeckoAttribution";
import { Unavailable } from "@/components/data/Unavailable";
import { TokenIcon } from "@/components/data/TokenIcon";
import { cardClass } from "@/components/ui/Card";
import { Flag } from "@/components/ui/Flag";
import { QuestionHeader } from "@/components/ui/Headings";
import { SegBar } from "@/components/ui/viz";
import type { MoneyInsight, PoolsInsight, UnusualInsight } from "@/lib/api/types";
import { DASH, formatDex, formatPct, formatRatio, formatShare, formatUsdCompact } from "@/lib/format";
import { cn } from "@/lib/cn";

const pct = (n: number | null | undefined) => formatPct(n, { sign: true, digits: 1 });
const chg = (n: number | null | undefined) => (
  <span className={n == null ? "" : n > 0 ? "text-up" : n < 0 ? "text-down" : ""}>{pct(n)}</span>
);
/** Compact dollars for table cells: "$585K", "$11.52M"; zero or missing is a dash. */
const usd = (n: number | null | undefined) => (!n ? DASH : formatUsdCompact(n));

/** Inline bar after a number, scaled to the column's largest value. */
const Bar = ({ frac, max }: { frac: number; max: number }) => (
  <i
    aria-hidden="true"
    className="inline-block h-2 rounded-r bg-series"
    style={{ width: Math.max(2, Math.min(1, frac) * max) }}
  />
);

function Tok({ mint, symbol, name, image, showName = true }: { mint: string; symbol: string; name: string; image?: string | null; showName?: boolean }) {
  return (
    <Link href={`/token/${mint}`} className="inline-flex items-center gap-2 hover:underline">
      <TokenIcon src={image ?? null} symbol={symbol} size={20} />
      <b className="font-medium">{symbol}</b>
      {showName && <small className="text-[12px] text-muted max-2xl:hidden">{name}</small>}
    </Link>
  );
}

function QSection({
  id,
  question,
  answer,
  note,
  onchain,
  testId,
  children,
}: {
  id: string;
  question: string;
  answer?: string;
  note: string;
  onchain: boolean;
  testId: string;
  children: ReactNode | null;
}) {
  return (
    <section
      aria-labelledby={id}
      data-testid={testId}
      className="mt-[68px] grid grid-cols-1 items-start gap-x-10 gap-y-5 lg:grid-cols-[minmax(0,4fr)_minmax(0,8fr)]"
    >
      <QuestionHeader id={id} question={question} answer={answer} note={note} />
      {children === null ? (
        <Unavailable reason="data_unavailable" />
      ) : (
        <div className={cn(cardClass, "overflow-hidden")}>
          <div className="relative overflow-x-auto">{children}</div>
          <CoinGeckoAttribution
            variant="inline"
            onchain={onchain}
            className="justify-between border-t border-line px-5 py-3 [&_a]:text-fg"
          />
        </div>
      )}
    </section>
  );
}

/** Rows shown in the unusual list; the rest are counted under the table. */
const UNUSUAL_ROWS = 12;

export function UnusualSection({ data }: { data: UnusualInsight | null | undefined }) {
  const shown = (data?.rows ?? []).slice(0, UNUSUAL_ROWS);
  const hidden = (data?.rows.length ?? 0) - shown.length;
  const max = Math.max(1, ...(data?.rows ?? []).map((r) => r.multiple));
  return (
    <QSection
      id="un-h"
      testId="unusual-section"
      question="Where is trading unusually active?"
      answer={data?.answer.text}
      note="Unusual means 24h volume at least twice the token's 7-day median day, on at least $100K of volume. Thin means a known liquidity under $250K across Solana DEX pools; a token with no liquidity figure is not flagged."
      onchain
    >
      {!data ? null : data.rows.length === 0 ? (
        <p className="px-5 py-6 text-sm text-muted">No tracked token is trading at twice its usual volume.</p>
      ) : (
        <table className="tbl">
          <caption className="sr-only">Tokens trading at twice their usual volume or more</caption>
          <thead>
            <tr>
              <th scope="col">Token</th>
              <th scope="col" data-numeric="">Volume vs normal</th>
              <th scope="col" data-numeric="">24h volume</th>
              <th scope="col" data-numeric="">24h</th>
              <th scope="col" data-numeric="">On-chain liquidity</th>
              <th scope="col"><span className="sr-only">Flag</span></th>
            </tr>
          </thead>
          <tbody>
            {shown.map((r) => (
              <tr key={r.mint}>
                <td><Tok mint={r.mint} symbol={r.symbol} name={r.name} image={r.image_url} /></td>
                <td data-numeric="">
                  <span className="inline-flex items-center justify-end gap-2.5">
                    {r.multiple.toFixed(1)}×<Bar frac={r.multiple / max} max={90} />
                  </span>
                </td>
                <td data-numeric="">{usd(r.volume_24h_usd)}</td>
                <td data-numeric="">{chg(r.change_24h_pct)}</td>
                <td data-numeric="">{usd(r.liquidity_usd)}</td>
                <td>
                  {r.thin_market ? (
                    <Flag title="Under $250K of on-chain liquidity">Thin market</Flag>
                  ) : r.stablecoin ? (
                    <Flag title="A stablecoin or another stable-value token, such as a tokenized treasury fund">Stable value</Flag>
                  ) : null}
                </td>
              </tr>
            ))}
          </tbody>
          {hidden > 0 && (
            <tfoot>
              <tr>
                <td colSpan={6} className="text-muted">
                  and {hidden} more {hidden === 1 ? "token" : "tokens"}, all on the token pages
                </td>
              </tr>
            </tfoot>
          )}
        </table>
      )}
    </QSection>
  );
}

export function MoneySection({ data }: { data: MoneyInsight | null | undefined }) {
  const rows = (data?.rows ?? []).slice(0, 10);
  const max = rows[0]?.volume_share || 1;
  return (
    <QSection
      id="mo-h"
      testId="money-section"
      question="Where is the money trading?"
      answer={data?.answer.text}
      note="Share of 24h volume on every market CoinGecko tracks, among the tracked Solana tokens."
      onchain
    >
      {!data ? null : (
        <table className="tbl">
          <caption className="sr-only">Share of 24h volume by token</caption>
          <thead>
            <tr>
              <th scope="col">Token</th>
              <th scope="col" data-numeric="">Share of 24h volume</th>
              <th scope="col" data-numeric="">24h volume</th>
              <th scope="col" data-numeric="">24h</th>
              <th scope="col" data-numeric="">Vs usual</th>
              <th scope="col" data-numeric="">DEX liquidity</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.mint}>
                <td><Tok mint={r.mint} symbol={r.symbol} name={r.name} image={r.image_url} showName={false} /></td>
                <td data-numeric="">
                  <span className="inline-flex items-center justify-end gap-2.5">
                    {formatShare(r.volume_share)}<Bar frac={r.volume_share / max} max={120} />
                  </span>
                </td>
                <td data-numeric="">{usd(r.volume_24h_usd)}</td>
                <td data-numeric="">{chg(r.change_24h_pct)}</td>
                <td data-numeric="">{r.volume_vs_median != null ? `${(1 + r.volume_vs_median).toFixed(1)}×` : DASH}</td>
                <td data-numeric="">{usd(r.liquidity_usd)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </QSection>
  );
}

/** "3 h", "12 days", "4 months". */
export function poolAge(days: number | null | undefined): string {
  if (days == null || !Number.isFinite(days)) return DASH;
  if (days < 1) return `${Math.max(1, Math.round(days * 24))} h`;
  if (days < 60) {
    const d = Math.round(days);
    return `${d} ${d === 1 ? "day" : "days"}`;
  }
  return `${Math.round(days / 30)} months`;
}

export function PoolsSection({ data }: { data: PoolsInsight | null | undefined }) {
  const rows = (data?.rows ?? []).slice().sort((a, b) => (b.volume_24h_usd ?? 0) - (a.volume_24h_usd ?? 0));
  return (
    <QSection
      id="po-h"
      testId="pools-section"
      question="Which pools are trending?"
      answer={data?.answer.text}
      note="GeckoTerminal's trending Solana pools. Volume ÷ liquidity shows how many times a pool's reserves changed hands in 24 hours."
      onchain
    >
      {!data ? null : (
        <table className="tbl">
          <caption className="sr-only">Trending Solana pools</caption>
          <thead>
            <tr>
              <th scope="col">Pool</th>
              <th scope="col" data-numeric="">Age</th>
              <th scope="col" data-numeric="">24h volume</th>
              <th scope="col" data-numeric="">Liquidity</th>
              <th scope="col" data-numeric="">Volume ÷ liquidity</th>
              <th scope="col" data-numeric="">Buys / sells</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((p) => (
              <tr key={p.address}>
                <td>
                  <Link href={`/pool/${p.address}`} prefetch={false} className="font-medium hover:underline">
                    {p.name ?? "Unnamed pool"}
                  </Link>
                  {p.dex && <span className="ml-1.5 text-muted">{formatDex(p.dex)}</span>}
                </td>
                <td data-numeric="">
                  {poolAge(p.age_days)}
                  {p.new_pool && <span className="ml-1.5 text-[11.5px] text-accent">new</span>}
                </td>
                <td data-numeric="">{usd(p.volume_24h_usd)}</td>
                <td data-numeric="">{usd(p.reserve_usd)}</td>
                <td data-numeric="">
                  {p.turnover != null ? `${p.turnover.toFixed(0)}×` : DASH}
                  {p.thin_pool && (
                    <Flag className="ml-1.5" title="Volume at least 20× the pool's liquidity">
                      Thin pool
                    </Flag>
                  )}
                </td>
                <td data-numeric="">
                  {p.buys_24h != null && p.sells_24h != null ? (
                    <span className="inline-flex items-center justify-end gap-2.5">
                      {p.sells_24h > 0 ? formatRatio(p.buys_24h / p.sells_24h) : DASH}
                      <SegBar
                        className="w-16"
                        height={6}
                        parts={[
                          { value: p.buys_24h, tone: "up", label: `Buys: ${p.buys_24h}` },
                          { value: p.sells_24h, tone: "down", label: `Sells: ${p.sells_24h}` },
                        ]}
                      />
                    </span>
                  ) : (
                    DASH
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </QSection>
  );
}
