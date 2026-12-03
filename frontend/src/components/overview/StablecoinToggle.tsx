import Form from "next/form";
import type { InsightPopulation } from "@/lib/api/types";

/**
 * Include or exclude stablecoins from the overview's counts. A plain GET form, so it works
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
          <b className="font-medium text-fg">Stablecoins included</b>
        ) : (
          <>
            <b className="font-medium text-fg">
              {excluded} {excluded === 1 ? "stablecoin" : "stablecoins"} excluded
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
          Include stablecoins
        </button>
      </Form>
      <details className="text-[13px]">
        <summary className="cursor-pointer rounded-sm text-accent marker:content-none">How stablecoins are spotted</summary>
        <p className="mt-2 max-w-[78ch]">
          A token counts as a stablecoin when CoinGecko lists it in its stablecoins category, and as a yield-bearing
          dollar token when it is in yield-bearing stablecoins. Only when CoinGecko has neither flag for a token does
          a price rule apply: between $0.95 and $1.50, a move under 1% over 7 days and under 2% in 24 hours. Euro,
          franc and gold tokens are not caught by the price rule.
        </p>
      </details>
    </div>
  );
}

/** `?stablecoins=include` counts stablecoins in every sentence; anything else excludes them. */
export function stablecoinMode(v: string | string[] | undefined): "include" | "exclude" {
  return (Array.isArray(v) ? v[0] : v) === "include" ? "include" : "exclude";
}
