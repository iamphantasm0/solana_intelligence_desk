import Image from "next/image";
import { cn } from "@/lib/cn";

export const COINGECKO_URL = "https://www.coingecko.com";
export const GECKOTERMINAL_URL = "https://www.geckoterminal.com";

type Props = {
  variant: "inline" | "footer";
  /** Add the GeckoTerminal link for on-chain widgets. */
  onchain?: boolean;
  className?: string;
};

const LOGO_SRC = "/brand/coingecko-logo.svg";
const LOGO_RATIO = 1000 / 219;
const LOGO_HEIGHT = { inline: 16, footer: 20 } as const;

/**
 * Required next to CoinGecko data (brand.coingecko.com attribution guide): "Powered by" beside the official
 * CoinGecko logo (white-text lockup, unmodified), linked to coingecko.com; on-chain widgets add the
 * GeckoTerminal source on the same line.
 */
export function CoinGeckoAttribution({ variant, onchain = false, className }: Props) {
  const height = LOGO_HEIGHT[variant];
  return (
    <p className={cn("flex flex-wrap items-center gap-x-2.5 gap-y-1.5 text-[12.5px] text-muted", className)} data-variant={variant}>
      {/* One link: "Powered by" + logo, named "Powered by CoinGecko" for screen readers. */}
      <a href={COINGECKO_URL} target="_blank" rel="noopener noreferrer" aria-label="Powered by CoinGecko" className="inline-flex items-center gap-2 hover:text-fg">
        <span>Powered by</span>
        <Image
          src={LOGO_SRC}
          alt="CoinGecko"
          width={Math.round(height * LOGO_RATIO)}
          height={height}
          unoptimized
          style={{ height, width: "auto" }}
          className="shrink-0"
        />
      </a>
      {onchain && (
        <>
          <span aria-hidden="true">·</span>
          <a href={GECKOTERMINAL_URL} target="_blank" rel="noopener noreferrer" className="hover:text-fg">
            On-chain data by <span className="font-semibold text-fg">GeckoTerminal</span>
          </a>
        </>
      )}
    </p>
  );
}
