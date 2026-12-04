import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Unavailable } from "@/components/data/Unavailable";
import { CoTraders } from "@/components/profile/CoTraders";
import { CoverageNote } from "@/components/profile/CoverageNote";
import { ProfileHeader } from "@/components/profile/ProfileHeader";
import { ProfileTags } from "@/components/profile/ProfileTags";
import { RecentTrades } from "@/components/profile/RecentTrades";
import { TokenActivityTable } from "@/components/profile/TokenActivityTable";
import { Statement } from "@/components/reports/Statement";
import { Card } from "@/components/ui/Card";
import { Message } from "@/components/ui/Message";
import { apiServer } from "@/lib/api/server";
import type { WalletProfile } from "@/lib/api/types";
import { BASE58_MINT } from "@/lib/chart-range";
import { shortAddress } from "@/lib/format";

export async function generateMetadata({ params }: PageProps<"/wallet/[address]">): Promise<Metadata> {
  const { address } = await params;
  if (!BASE58_MINT.test(address)) return { title: "Wallet not found" };
  return { title: `Wallet ${shortAddress(address)}`, description: "Recent trades and observed behaviour for a Solana wallet." };
}

export default async function WalletPage({ params }: PageProps<"/wallet/[address]">) {
  const { address } = await params;
  if (!BASE58_MINT.test(address)) notFound();
  const res = await apiServer<WalletProfile>(`/api/v1/wallets/${address}`);
  if (!res.ok) {
    if (res.status === 404 || res.status === 422) {
      return (
        <Message
          title="Wallet not found"
          body="We could not find a Solana wallet with that address. Check the address and try again."
        />
      );
    }
    return (
      <div className="mx-auto max-w-lg py-16">
        <Unavailable reason="data_unavailable" />
      </div>
    );
  }

  const profile = res.data;
  return (
    <div>
      <ProfileHeader profile={profile} />
      {profile.read.length > 0 && (
        <Card title="The read" aside={<span className="text-xs text-muted">Computed from this wallet&apos;s trades</span>} className="mb-3">
          <ul className="grid gap-x-8 gap-y-3 md:grid-cols-2">
            {profile.read.map((s, i) => (
              <Statement key={i} statement={s} />
            ))}
          </ul>
        </Card>
      )}
      <div className="space-y-3">
        <ProfileTags tags={profile.tags} />
        <CoTraders rows={profile.co_traders ?? []} unavailable={"co_trading" in profile.unavailable} />
        {profile.token_activity.length > 0 && <TokenActivityTable rows={profile.token_activity} pnl={profile.pnl} />}
        {profile.recent_trades.length > 0 && <RecentTrades trades={profile.recent_trades} />}
      </div>
      <CoverageNote profile={profile} />
    </div>
  );
}
