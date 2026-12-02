import type { components } from "@/lib/api/schema";

type TokenLinks = components["schemas"]["TokenLinks"];

const ITEMS: [keyof TokenLinks, string][] = [
  ["homepage", "Website"],
  ["twitter", "X / Twitter"],
  ["telegram", "Telegram"],
  ["explorer_solscan", "Solscan"],
  ["geckoterminal", "GeckoTerminal"],
  ["coingecko", "CoinGecko"],
];

export function ExternalLinks({ links }: { links: TokenLinks }) {
  const present = ITEMS.filter(([k]) => !!links[k]);
  if (present.length === 0) return null;
  return (
    <ul className="flex flex-wrap gap-2" aria-label="External links">
      {present.map(([k, label]) => (
        <li key={k}>
          <a
            href={links[k]!}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-block rounded-sm border border-line px-2.5 py-1 text-[13px] hover:bg-hover"
          >
            {label} <span aria-hidden="true">↗</span>
          </a>
        </li>
      ))}
    </ul>
  );
}
