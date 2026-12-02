export default function Home() {
  return (
    <div className="flex min-h-screen flex-1 flex-col bg-neutral-950 text-neutral-100">
      <main className="flex flex-1 items-center justify-center px-6">
        <h1 className="text-center text-3xl font-semibold tracking-tight">
          Solana Intelligence Desk — coming soon
        </h1>
      </main>
      <footer className="px-6 py-6 text-center text-sm text-neutral-400">
        <a
          href="https://www.coingecko.com/en/api"
          target="_blank"
          rel="noopener noreferrer"
          className="underline hover:text-neutral-200"
        >
          Data provided by CoinGecko
        </a>
      </footer>
    </div>
  );
}
