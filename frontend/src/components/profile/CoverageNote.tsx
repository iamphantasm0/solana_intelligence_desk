import { CoinGeckoAttribution } from "@/components/attribution/CoinGeckoAttribution";
import type { WalletProfile } from "@/lib/api/types";
import { formatUsdCompact } from "@/lib/format";

/** What the figures cover and what they leave out, plus CoinGecko's totals and attribution. */
export function CoverageNote({ profile }: { profile: WalletProfile }) {
  const { coverage, pnl, unavailable } = profile;
  return (
    <section aria-labelledby="coverage-h" className="mt-6 space-y-3 text-[13px] text-muted" data-testid="coverage-note">
      <h2 id="coverage-h" className="text-[15px] font-semibold text-fg">
        Coverage and limitations
      </h2>
      <p>{coverage.note}</p>
      {pnl ? (
        <p>
          All-time, from CoinGecko: Realized PnL (CoinGecko) {formatUsdCompact(pnl.total_realized_usd)}, Unrealized PnL
          (CoinGecko) {formatUsdCompact(pnl.total_unrealized_usd)}. SID does not compute these figures, they can be wrong
          for individual wallets, and nothing on this page is derived from them.
        </p>
      ) : (
        unavailable.pnl && <p role="status">CoinGecko&apos;s PnL figures are temporarily unavailable for this wallet.</p>
      )}
      <p>Tags and sentences describe trades seen in the window. They say nothing about who controls the wallet.</p>
      <CoinGeckoAttribution variant="inline" onchain />
    </section>
  );
}
