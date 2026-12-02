import Link from "next/link";
import { SearchBox } from "./SearchBox";

const NAV = [
  { href: "/", label: "Overview" },
  { href: "/discover", label: "Discover" },
  { href: "/reports", label: "Reports" },
  { href: "/methodology", label: "Methodology" },
];

export function Header() {
  return (
    <header className="sticky top-0 z-20 border-b border-line bg-surface/95 backdrop-blur">
      <div className="mx-auto flex max-w-[1400px] flex-wrap items-center gap-x-6 gap-y-2 px-4 py-2.5 sm:px-6">
        <Link
          href="/"
          className="font-display text-[19px] leading-none font-medium tracking-tight"
          aria-label="Solana Intelligence Desk, home"
        >
          <span className="text-accent">Solana</span> Intelligence Desk
        </Link>
        <nav aria-label="Primary" className="order-3 -mx-1 flex w-full gap-1 overflow-x-auto sm:order-none sm:mx-0 sm:w-auto">
          {NAV.map((n) => (
            <Link
              key={n.href}
              href={n.href}
              className="rounded-sm px-2 py-1 text-[13px] text-muted hover:bg-hover hover:text-fg"
            >
              {n.label}
            </Link>
          ))}
        </nav>
        <div className="ml-auto flex min-w-0 flex-1 justify-end sm:flex-none sm:basis-80">
          <SearchBox />
        </div>
      </div>
    </header>
  );
}
