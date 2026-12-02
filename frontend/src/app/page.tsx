import { CoinGeckoAttribution } from "@/components/attribution/CoinGeckoAttribution";

export default function Home() {
  return (
    <section className="space-y-3">
      <h1 className="text-3xl">Overview</h1>
      <p className="text-muted">Overview coming in Task 2.2.</p>
      <CoinGeckoAttribution variant="inline" onchain />
    </section>
  );
}
