import { CoinGeckoAttribution } from "@/components/attribution/CoinGeckoAttribution";

export function Footer() {
  return (
    <footer className="mt-14 border-t border-line pt-[22px] pb-10 text-[12.5px] text-muted">
      <div className="mx-auto flex max-w-[1340px] flex-wrap justify-between gap-x-6 gap-y-2.5 px-4 sm:px-8">
        <div className="max-w-[72ch] space-y-1">
          <p>
            <strong className="font-semibold text-fg">Not financial advice.</strong> Independent research tool, not
            affiliated with Solana, CoinGecko or GeckoTerminal.
          </p>
          <p>Indicators are computed analysis of public market data, defined on the methodology page. They are not safety ratings.</p>
        </div>
        <CoinGeckoAttribution variant="footer" onchain />
      </div>
    </footer>
  );
}
