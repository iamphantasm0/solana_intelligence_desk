/**
 * Content-Security-Policy for every page. Shipped as Report-Only first (see docs/runbook.md, "CSP"):
 * browsers report violations in the console but block nothing. Built per request so the script
 * nonce is fresh (Next.js reads the nonce from the request's CSP header during server rendering).
 */
const IMAGE_HOSTS = [
  "https://coin-images.coingecko.com",
  "https://assets.coingecko.com",
  "https://assets.geckoterminal.com",
  "https://www.coingecko.com",
];

export function buildCsp(nonce: string, isDev: boolean): string {
  const directives = [
    "default-src 'self'",
    // 'strict-dynamic' lets the nonced Next.js runtime load its own chunks.
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${isDev ? " 'unsafe-eval'" : ""}`,
    // Inline style attributes (React style props, chart widgets) need 'unsafe-inline'; scripts are the
    // injection risk this policy is for.
    "style-src 'self' 'unsafe-inline'",
    // Token logos come from CoinGecko; wallet-standard wallets supply data: icons.
    `img-src 'self' data: ${IMAGE_HOSTS.join(" ")}`,
    "font-src 'self'",
    // The API is same-origin behind Caddy; wallets are driven through window.* (no network from the page).
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ];
  return directives.join("; ");
}

export const CSP_HEADER = "Content-Security-Policy-Report-Only";
