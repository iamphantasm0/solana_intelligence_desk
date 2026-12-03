import type { components } from "@/lib/api/schema";

type TokenLinks = components["schemas"]["TokenLinks"];

const ITEMS: [keyof TokenLinks, string][] = [
  ["coingecko", "CoinGecko"],
  ["geckoterminal", "GeckoTerminal"],
  ["explorer_solscan", "Solscan"],
  ["homepage", "Website"],
  ["twitter", "X / Twitter"],
  ["telegram", "Telegram"],
];

/** The token's external pages as underlined text links. */
export function ExternalLinks({ links }: { links: TokenLinks }) {
  const present = ITEMS.filter(([k]) => !!links[k]);
  if (present.length === 0) return null;
  return (
    <ul className="contents" aria-label="External links">
      {present.map(([k, label]) => (
        <li key={k}>
          <a href={links[k]!} target="_blank" rel="noopener noreferrer" className="link-u">
            {label}
          </a>
        </li>
      ))}
    </ul>
  );
}
