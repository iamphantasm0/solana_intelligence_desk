import Form from "next/form";
import type { InsightPopulation } from "@/lib/api/types";

/**
 * Include or exclude stablecoins and other stable-value tokens from the overview's counts. A plain GET form, so it works
 * without JavaScript and the state lives in the URL (`?stablecoins=include`). The button is a
 * switch: Space and Enter both toggle it.
 */
export function StablecoinToggle({ population }: { population: InsightPopulation | null | undefined }) {
  const include = population?.stablecoins === "include";
  const excluded = population?.stablecoins_excluded ?? 0;
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-2 text-[13px] text-muted">
      <span data-testid="stablecoin-note">
        {include ? (
          <b className="font-medium text-fg">Stable-value tokens included</b>
        ) : (
          <>
            <b className="font-medium text-fg">
              {excluded} stable-value {excluded === 1 ? "token" : "tokens"} excluded
            </b>{" "}
            from breadth, movers, volume share and unusual activity
          </>
        )}
      </span>
      <Form action="/" scroll={false} replace className="inline-flex">
        <input type="hidden" name="stablecoins" value={include ? "exclude" : "include"} />
        <button
          type="submit"
          role="switch"
          aria-checked={include}
          className="group inline-flex cursor-pointer items-center gap-2 rounded-md text-[13px] text-fg focus-visible:outline-offset-[3px]"
        >
          <span
            aria-hidden="true"
            className="relative h-[18px] w-8 flex-none rounded-full border border-line bg-dim transition-colors group-aria-checked:border-accent-fill group-aria-checked:bg-accent-fill"
          >
            <span className="absolute top-[2px] left-[2px] size-3 rounded-full bg-muted transition-transform group-aria-checked:translate-x-3.5 group-aria-checked:bg-on-accent" />
          </span>
          Include stable-value tokens
        </button>
      </Form>
      <details className="text-[13px]">
        <summary className="cursor-pointer rounded-sm text-accent marker:content-none">What counts as stable-value</summary>
        <p className="mt-2 max-w-[78ch]">
          Stablecoins and tokens that hold a steady value, such as tokenized treasury and money-market funds. A token
          counts when CoinGecko lists it as a stablecoin, a yield-bearing stablecoin, or a tokenized treasury, T-bill,
          money-market fund or credit token. Any other token counts when it barely moved: within 0.5% over 24 hours and
          1.5% over 7 days, at any price. Without CoinGecko flags, a price rule also applies: between $0.95 and $1.50,
          under 1% over 7 days and under 2% in 24 hours.
        </p>
      </details>
    </div>
  );
}

/** `?stablecoins=include` counts stable-value tokens in every sentence; anything else excludes them. */
export function stablecoinMode(v: string | string[] | undefined): "include" | "exclude" {
  return (Array.isArray(v) ? v[0] : v) === "include" ? "include" : "exclude";
}
