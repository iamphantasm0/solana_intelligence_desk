import { CoinGeckoAttribution } from "@/components/attribution/CoinGeckoAttribution";

export function Footer() {
  return (
    <footer className="mt-16 border-t border-line bg-sunken">
      <div className="mx-auto flex max-w-[1400px] flex-col gap-3 px-4 py-6 sm:flex-row sm:items-start sm:justify-between sm:px-6">
        <div className="space-y-1.5">
          <CoinGeckoAttribution variant="footer" onchain />
          <p className="max-w-xl text-xs text-faint">
            Indicators are computed analysis of public market data, defined on the
            methodology page. They are not safety ratings.
          </p>
        </div>
        <p className="text-[13px] font-medium text-muted">Not financial advice</p>
      </div>
    </footer>
  );
}
