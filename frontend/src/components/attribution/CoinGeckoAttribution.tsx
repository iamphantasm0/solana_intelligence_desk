import { cn } from "@/lib/cn";

export const COINGECKO_URL = "https://www.coingecko.com";
export const GECKOTERMINAL_URL = "https://www.geckoterminal.com";

type Props = {
  variant: "inline" | "footer";
  /** Add the GeckoTerminal link for on-chain widgets. */
  onchain?: boolean;
  className?: string;
};

/**
 * Required next to CoinGecko data. Text-only attribution, which the attribution guide allows.
 * TODO: add the official CoinGecko logo SVG under public/brand/ and render it before the text.
 */
export function CoinGeckoAttribution({ variant, onchain = false, className }: Props) {
  return (
    <p
      className={cn("flex flex-wrap gap-x-[22px] gap-y-1.5 text-[12.5px] text-muted", className)}
      data-variant={variant}
    >
      <a href={COINGECKO_URL} target="_blank" rel="noopener noreferrer" className="link-u">
        Data provided by CoinGecko
      </a>
      {onchain && (
        <a href={GECKOTERMINAL_URL} target="_blank" rel="noopener noreferrer" className="link-u">
          On-chain data provided by GeckoTerminal
        </a>
      )}
    </p>
  );
}
