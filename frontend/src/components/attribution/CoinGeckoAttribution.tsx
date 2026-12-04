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
 * Required next to CoinGecko data: the official logo (white-text lockup for dark backgrounds, unmodified,
 * from brand.coingecko.com) plus the text attribution, both linked to coingecko.com.
 */
export function CoinGeckoAttribution({ variant, onchain = false, className }: Props) {
  const height = LOGO_HEIGHT[variant];
  return (
    <p
      className={cn("flex flex-wrap items-center gap-x-[22px] gap-y-1.5 text-[12.5px] text-muted", className)}
      data-variant={variant}
    >
      {/* One link: the logo is decorative inside it, so screen readers and keyboard users get a single stop. */}
      <a
        href={COINGECKO_URL}
        target="_blank"
        rel="noopener noreferrer"
        className="inline-flex items-center gap-x-[22px] gap-y-1.5"
      >
        <Image
          src={LOGO_SRC}
          alt=""
          width={Math.round(height * LOGO_RATIO)}
          height={height}
          unoptimized
          style={{ height, width: "auto" }}
          className="shrink-0"
        />
        <span className="link-u">Data provided by CoinGecko</span>
      </a>
      {onchain && (
        <a href={GECKOTERMINAL_URL} target="_blank" rel="noopener noreferrer" className="link-u">
          On-chain data provided by GeckoTerminal
        </a>
      )}
    </p>
  );
}
