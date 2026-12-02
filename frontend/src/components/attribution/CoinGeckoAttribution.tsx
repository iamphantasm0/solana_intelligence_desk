import { cn } from "@/lib/cn";

const COINGECKO_URL = "https://www.coingecko.com/en/api";

type Props = {
  variant: "inline" | "footer";
  /** Add the GeckoTerminal line for on-chain widgets. */
  onchain?: boolean;
  className?: string;
};

/**
 * Required on every page that shows CoinGecko data.
 * TODO: add the official CoinGecko logo SVG under public/brand/ and render it before the text.
 * brand.coingecko.com blocks automated download, so this ships text-only attribution,
 * which the attribution guide allows.
 */
export function CoinGeckoAttribution({ variant, onchain = false, className }: Props) {
  return (
    <p
      className={cn(
        "text-muted",
        variant === "inline" ? "text-xs" : "text-[13px]",
        className,
      )}
      data-variant={variant}
    >
      <a
        href={COINGECKO_URL}
        target="_blank"
        rel="noopener noreferrer"
        className="underline decoration-line-strong underline-offset-2 hover:text-fg hover:decoration-accent"
      >
        Data provided by CoinGecko
      </a>
      {onchain && (
        <>
          <span className="mx-2 text-faint" aria-hidden="true">
            /
          </span>
          <span>On-chain data via GeckoTerminal (CoinGecko API)</span>
        </>
      )}
    </p>
  );
}
