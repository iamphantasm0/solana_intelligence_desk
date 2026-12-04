import type { Metadata } from "next";
import { PageTitle } from "@/components/ui/Headings";
import { WatchlistView } from "@/components/wallet/WatchlistView";

export const metadata: Metadata = { title: "Watchlist" };

export default function WatchlistPage() {
  return (
    <div>
      <PageTitle
        title="Watchlist"
        lede="Tokens you follow, and the research reports you created while signed in. Sign in with a Solana wallet; it proves you own the address and sends no transaction."
      />
      <WatchlistView />
    </div>
  );
}
