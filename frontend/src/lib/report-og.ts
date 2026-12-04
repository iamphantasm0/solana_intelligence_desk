import type { StoredReport } from "@/lib/api/types";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const MAX_HEADLINE = 160;

export type OgContent = { symbol: string; name: string; date: string; headline: string; footer: string };

/** What the share image says. Everything comes from the stored payload: no fresh data is fetched. */
export function ogContent(payload: StoredReport["payload"]): OgContent {
  const d = new Date(payload.generated_at);
  const date = Number.isNaN(d.getTime()) ? "" : `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()}`;
  const fact = payload.sections.flatMap((s) => s.statements).find((s) => s.kind === "fact")?.text;
  let headline = fact ?? `Research report on ${payload.subject.name} (${payload.subject.symbol}), a Solana token.`;
  if (headline.length > MAX_HEADLINE) headline = `${headline.slice(0, MAX_HEADLINE - 1).trimEnd()}…`;
  return { symbol: payload.subject.symbol, name: payload.subject.name, date, headline, footer: "SID · Data: CoinGecko" };
}
