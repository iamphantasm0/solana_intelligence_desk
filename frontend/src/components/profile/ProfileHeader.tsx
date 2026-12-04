import { AsOfBadge } from "@/components/data/AsOfBadge";
import { CopyButton } from "@/components/token/CopyButton";
import type { WalletProfile } from "@/lib/api/types";
import { formatRelativeTime, formatUsd, shortAddress } from "@/lib/format";
import { BigFigure } from "@/components/ui/BigFigure";

const count = (n: number) => n.toLocaleString("en-US");

/** The wallet address, its Solscan link and the 7-day activity figures. */
export function ProfileHeader({ profile }: { profile: WalletProfile }) {
  const { activity: a, coverage } = profile;
  return (
    <header className="mt-7 mb-6 space-y-5 sm:mt-11">
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
        <div className="min-w-0">
          <p className="text-[13px] text-muted">Wallet</p>
          <h1 className="num font-serif text-[30px] leading-none tracking-[-0.01em] break-all sm:text-[44px]" title={profile.address}>
            {shortAddress(profile.address, 6, 6)}
          </h1>
        </div>
        <div className="flex flex-wrap items-center gap-x-3.5 gap-y-1.5 text-[13px] text-muted">
          <CopyButton value={profile.address} label="Copy wallet address" />
          <a href={profile.explorer_url} target="_blank" rel="noopener noreferrer" className="link-u">
            View on Solscan
          </a>
          <AsOfBadge asOf={profile.as_of} stale={profile.stale} />
        </div>
      </div>
      <p className="text-[13px] text-muted" data-testid="coverage-line">
        {coverage.truncated
          ? `Latest ${count(coverage.trades_seen)} trades (history truncated)`
          : `${count(coverage.trades_seen)} ${coverage.trades_seen === 1 ? "trade" : "trades"} in the last 7 days`}
        {" · "}source: CoinGecko wallet trades
      </p>
      {a.trades_7d > 0 && (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <BigFigure label="Trades" value={count(a.trades_7d)} sub={`${count(a.tokens_7d)} tokens · ${count(a.pools_7d)} pools`} />
          <BigFigure label="Bought" value={formatUsd(a.buy_usd_7d)} sub="at trade time" />
          <BigFigure label="Sold" value={formatUsd(a.sell_usd_7d)} sub={`net ${formatUsd(a.net_usd_7d)}`} />
          <BigFigure
            label="Median trade"
            value={formatUsd(a.median_trade_usd)}
            sub={`last trade ${formatRelativeTime(a.last_trade_at)}`}
          />
        </div>
      )}
    </header>
  );
}
